#!/usr/bin/env python3
"""Large-scale differential correctness suite: DuckBlood vs DuckDB.

Catches hash-tag collision bugs, high-cardinality aggregation/join regressions,
IEEE-754 float (-0.0 / NaN) edge cases, decimal precision drift, and sort/window
discrepancies that small SQLLogicTest tables miss.
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def find_duckdb():
    for cand in [
        shutil.which("duckdb"),
        os.path.expanduser("~/.local/share/mise/installs/duckdb/latest/duckdb"),
        "/usr/local/bin/duckdb",
        "/usr/bin/duckdb",
    ]:
        if cand and os.access(cand, os.X_OK):
            return cand
    return None


def make_queries(rows: int, weak_hash: bool, without: str):
    prefix = ""
    if weak_hash:
        prefix += "SET duckblood_weak_hash_tags = true;\n"
    if without:
        prefix += f"SET duckblood_without = '{without}';\n"

    small = max(1000, rows // 10)
    mid = max(5000, rows // 3)
    return [
        ("agg_i64_high_card", prefix, f"""
WITH t AS (SELECT (i % {small}) AS k, i AS v FROM range({rows}) r(i))
SELECT count(*), sum(s), min(k), max(k) FROM (
    SELECT k, sum(v) AS s, count(*) AS c FROM t GROUP BY k
);"""),
        ("agg_i64_adjacent_runs", prefix, f"""
WITH t AS (SELECT (i / 16) AS k, (i % 97) AS v FROM range({rows}) r(i))
SELECT count(*), sum(s), sum(c) FROM (
    SELECT k, sum(v) AS s, count(*) AS c FROM t GROUP BY k
);"""),
        ("agg_varchar_high_card", prefix, f"""
WITH t AS (SELECT ('key_' || (i % {small})::VARCHAR) AS k, (i % 1000) AS v FROM range({mid}) r(i))
SELECT count(*), sum(s), min(k), max(k) FROM (
    SELECT k, sum(v) AS s FROM t GROUP BY k
);"""),
        ("agg_case_filter_shared", prefix, f"""
WITH t AS (SELECT (i % 256) AS k, i AS v, (i % 7) AS m FROM range({rows}) r(i))
SELECT k,
       count(CASE WHEN m = 0 THEN 1 END) AS c0,
       sum(CASE WHEN m = 0 THEN v END) AS s0,
       sum(CASE WHEN m = 0 THEN v ELSE 0 END) AS s0z,
       min(CASE WHEN m IN (1, 2) THEN v END) AS mn12,
       max(CASE WHEN m IN (1, 2) THEN v END) AS mx12
FROM t GROUP BY k ORDER BY k LIMIT 25;"""),
        ("agg_float_signed_zero_nan", prefix, f"""
WITH t AS (
    SELECT CASE WHEN i % 5 = 0 THEN -0.0::DOUBLE
                WHEN i % 5 = 1 THEN 0.0::DOUBLE
                WHEN i % 5 = 2 THEN 'nan'::DOUBLE
                ELSE (i % 100)::DOUBLE END AS k,
           i AS v
    FROM range({small}) r(i)
)
SELECT count(*), sum(c) FROM (SELECT k, count(*) AS c FROM t GROUP BY k);"""),
        ("distinct_multi_col", prefix, f"""
WITH t AS (SELECT (i % {small}) AS a, (i % 37) AS b FROM range({rows}) r(i))
SELECT count(*) FROM (SELECT DISTINCT a, b FROM t);"""),
        ("join_inner_selective", prefix, f"""
WITH l AS (SELECT i AS k, (i % 1000) AS lv FROM range({rows}) r(i)),
     r AS (SELECT (i * 17) AS k, i AS rv FROM range({small}) r(i))
SELECT count(*), sum(l.lv + r.rv) FROM l JOIN r ON l.k = r.k;"""),
        ("join_left_anti_semi", prefix, f"""
WITH l AS (SELECT (i % {small}) AS k, i AS lv FROM range({mid}) r(i)),
     r AS (SELECT (i * 3) AS k, i AS rv FROM range({small // 2}) r(i))
SELECT
    (SELECT count(*) FROM l LEFT JOIN r ON l.k = r.k WHERE r.k IS NULL) AS left_unmatched,
    (SELECT count(*) FROM l WHERE EXISTS (SELECT 1 FROM r WHERE r.k = l.k)) AS semi_cnt,
    (SELECT count(*) FROM l WHERE NOT EXISTS (SELECT 1 FROM r WHERE r.k = l.k)) AS anti_cnt;"""),
        ("join_varchar_keys", prefix, f"""
WITH l AS (SELECT ('v_' || (i % {small // 2})::VARCHAR) AS k, i AS lv FROM range({mid}) r(i)),
     r AS (SELECT ('v_' || i::VARCHAR) AS k, (i * 2) AS rv FROM range({small // 3}) r(i))
SELECT count(*), sum(l.lv + r.rv) FROM l JOIN r ON l.k = r.k;"""),
        ("topn_order_limit", prefix, f"""
WITH t AS (SELECT ((i * 2654435761) % {rows}) AS k, i AS v FROM range({rows}) r(i))
SELECT k, v FROM t ORDER BY k DESC, v ASC LIMIT 20;"""),
        ("top_key_across_join", prefix, f"""
WITH dim AS (SELECT i AS id, (i * 13 % {small}) AS rank_key FROM range({small}) r(i)),
     fact AS (SELECT (i % {small}) AS dim_id, (i % 500) AS amt FROM range({rows}) r(i))
SELECT dim.rank_key, sum(fact.amt) AS total
FROM fact JOIN dim ON fact.dim_id = dim.id
GROUP BY dim.rank_key
ORDER BY dim.rank_key ASC
LIMIT 15;"""),
        ("window_partition_running", prefix, f"""
WITH t AS (SELECT (i % 64) AS p, i AS o, (i % 100) AS v FROM range({mid}) r(i))
SELECT p, rn, rs FROM (
    SELECT p,
           row_number() OVER (PARTITION BY p ORDER BY o) AS rn,
           sum(v) OVER (PARTITION BY p ORDER BY o ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS rs
    FROM t
) WHERE rn = {max(1, mid // 64)} ORDER BY p LIMIT 16;"""),
        ("set_ops_union_except", prefix, f"""
WITH a AS (SELECT i AS k FROM range({small}) r(i)),
     b AS (SELECT (i + {small // 2}) AS k FROM range({small}) r(i))
SELECT
    (SELECT count(*) FROM (SELECT k FROM a UNION SELECT k FROM b)) AS u_cnt,
    (SELECT count(*) FROM (SELECT k FROM a INTERSECT SELECT k FROM b)) AS i_cnt,
    (SELECT count(*) FROM (SELECT k FROM a EXCEPT SELECT k FROM b)) AS e_cnt;"""),
        ("decimal_agg_precision", prefix, f"""
WITH t AS (SELECT (i % 500) AS k, ((i % 10000) / 100.0)::DECIMAL(12, 2) AS d FROM range({mid}) r(i))
SELECT count(*), sum(s) FROM (SELECT k, sum(d) AS s FROM t GROUP BY k);"""),
    ]


def run_sql_duckdb(duckdb_bin: str, sql: str, timeout: int):
    p = subprocess.run(
        [duckdb_bin, "-no-agent", "-csv", "-noheader", ":memory:", "-c", sql],
        capture_output=True, text=True, timeout=timeout,
    )
    if p.returncode != 0:
        return None, p.stderr.strip()
    return [line.strip() for line in p.stdout.strip().splitlines() if line.strip()], None


def run_sql_duckblood(db_bin: str, prefix: str, sql: str, timeout: int):
    full_sql = prefix + sql
    p = subprocess.run(
        [db_bin, "-csv", "-noheader", "-c", full_sql],
        capture_output=True, text=True, timeout=timeout,
    )
    if p.returncode != 0:
        return None, (p.stderr.strip() or p.stdout.strip())
    return [line.strip() for line in p.stdout.strip().splitlines() if line.strip()], None


def main():
    repo_root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description="Large-scale differential suite: DuckBlood vs DuckDB")
    ap.add_argument("--bin", default=str(repo_root / ".tmp/duckblood"), help="DuckBlood CLI binary")
    ap.add_argument("--duckdb", default="", help="DuckDB CLI binary")
    ap.add_argument("--rows", type=int, default=300000, help="Scale row count (e.g. 300000 or 3000000)")
    ap.add_argument("--weak-hash-tags", action="store_true", help="Enable 4-bit weak hash tags in DuckBlood")
    ap.add_argument("--without", default="", help="Comma-separated shortcuts to disable in DuckBlood")
    ap.add_argument("--filter", default="", help="Only run queries whose name contains substring")
    ap.add_argument("--timeout", type=int, default=120)
    args = ap.parse_args()

    duckdb_bin = args.duckdb or find_duckdb()
    if not duckdb_bin:
        print("ERROR: duckdb binary not found", file=sys.stderr)
        return 2
    if not os.access(args.bin, os.X_OK):
        print(f"ERROR: duckblood binary not executable: {args.bin}", file=sys.stderr)
        return 2

    queries = make_queries(args.rows, args.weak_hash_tags, args.without)
    if args.filter:
        queries = [q for q in queries if args.filter.lower() in q[0].lower()]

    mode_tag = f"rows={args.rows}"
    if args.weak_hash_tags:
        mode_tag += " weak-hash-tags"
    if args.without:
        mode_tag += f" without={args.without}"
    print(f"=== diff-large ({mode_tag}) ===")

    passed = 0
    failed = 0
    for name, prefix, sql in queries:
        t0 = time.perf_counter()
        ref_rows, ref_err = run_sql_duckdb(duckdb_bin, sql, args.timeout)
        t_ref = (time.perf_counter() - t0) * 1000.0
        t1 = time.perf_counter()
        got_rows, got_err = run_sql_duckblood(args.bin, prefix, sql, args.timeout)
        t_got = (time.perf_counter() - t1) * 1000.0
        if ref_err or got_err:
            print(f"[FAIL] {name:28s} ref_err={ref_err!r} got_err={got_err!r}")
            failed += 1
        elif ref_rows != got_rows:
            print(f"[FAIL] {name:28s} MISMATCH (duckdb={t_ref:.0f}ms duckblood={t_got:.0f}ms)")
            print(f"  expected ({len(ref_rows)} rows): {ref_rows[:5]}")
            print(f"  actual   ({len(got_rows)} rows): {got_rows[:5]}")
            failed += 1
        else:
            ratio = t_got / max(0.1, t_ref)
            print(f"[PASS] {name:28s} duckdb={t_ref:7.1f}ms  duckblood={t_got:7.1f}ms  ({ratio:.2f}x)")
            passed += 1

    print(f"Summary: {passed}/{passed + failed} large differential queries matched DuckDB")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
