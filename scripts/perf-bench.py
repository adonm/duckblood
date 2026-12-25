#!/usr/bin/env python3
"""Paired microbenchmark suite for DuckBlood OLAP kernels."""
import argparse
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

BENCHMARKS = [
    ("Expr Arith+Cmp+Cast (500K rows)", """
statement ok
CREATE TABLE t AS SELECT i AS a, (i * 1.5)::DOUBLE AS b, (i % 97 + 1) AS c FROM range(500000) r(i);

query I
SELECT count(*) FROM t WHERE (b - 10.0) / 3.0 > 100.0 AND (a % c) = 0 AND CAST(a AS DOUBLE) > 1000.0;
----
26484
"""),
    ("Expr String LIKE+Lower+Case (300K rows)", """
statement ok
CREATE TABLE t AS SELECT ('item_' || (i % 1000)::VARCHAR || '_suffix') AS s, i AS v FROM range(300000) r(i);

query I
SELECT count(*) FROM t WHERE s LIKE 'item_42%' AND length(s) > 10 AND CASE WHEN v % 2 = 0 THEN v > 100 ELSE v > 200 END;
----
3299
"""),
    ("HashAgg 1-key i64 Low-Card (500K rows, 1K grps)", """
statement ok
CREATE TABLE t AS SELECT (i % 1000) AS k, i AS v, (i * 0.5)::DOUBLE AS d FROM range(500000) r(i);

query I
SELECT count(*) FROM (SELECT k, count(*), sum(v), avg(d), min(v), max(v) FROM t GROUP BY k);
----
1000
"""),
    ("HashAgg 1-key i64 High-Card (300K rows, 50K grps)", """
statement ok
CREATE TABLE t AS SELECT (i % 50000) AS k, i AS v FROM range(300000) r(i);

query I
SELECT count(*) FROM (SELECT k, sum(v), count(*) FROM t GROUP BY k);
----
50000
"""),
    ("HashAgg Varchar Key (300K rows, 5K grps)", """
statement ok
CREATE TABLE t AS SELECT ('grp_' || (i % 5000)::VARCHAR) AS k, i AS v FROM range(300000) r(i);

query I
SELECT count(*) FROM (SELECT k, count(*), sum(v) FROM t GROUP BY k);
----
5000
"""),
    ("HashJoin i64 Equi-Join (200K x 50K)", """
statement ok
CREATE TABLE r AS SELECT i AS k, (i * 2) AS rv FROM range(50000) t(i);

statement ok
CREATE TABLE l AS SELECT (i % 50000) AS k, i AS lv FROM range(200000) t(i);

query I
SELECT sum(l.lv + r.rv) FROM l JOIN r ON l.k = r.k;
----
29999700000
"""),
    ("HashJoin Selective Probe (400K x 5K)", """
statement ok
CREATE TABLE r AS SELECT (i * 10) AS k, i AS rv FROM range(5000) t(i);

statement ok
CREATE TABLE l AS SELECT i AS k, i AS lv FROM range(400000) t(i);

query I
SELECT count(*) FROM l JOIN r ON l.k = r.k;
----
5000
"""),
    ("HashJoin Varchar Equi-Join (100K x 20K)", """
statement ok
CREATE TABLE r AS SELECT ('k_' || i::VARCHAR) AS k, i AS rv FROM range(20000) t(i);

statement ok
CREATE TABLE l AS SELECT ('k_' || (i % 20000)::VARCHAR) AS k, i AS lv FROM range(100000) t(i);

query I
SELECT count(*) FROM l JOIN r ON l.k = r.k;
----
100000
"""),
    ("Range Join Inequality (5K x 5K)", """
statement ok
CREATE TABLE a AS SELECT i AS x FROM range(5000) t(i);

statement ok
CREATE TABLE b AS SELECT i AS y FROM range(5000) t(i);

query I
SELECT count(*) FROM a JOIN b ON a.x >= b.y AND a.x <= b.y + 3;
----
19994
"""),
    ("Top-N ORDER BY i64 LIMIT 20 (500K rows)", """
statement ok
CREATE TABLE t AS SELECT ((i * 2654435761) % 500000) AS k, i AS v FROM range(500000) r(i);

query I
SELECT count(*) FROM (SELECT k, v FROM t ORDER BY k DESC LIMIT 20);
----
20
"""),
    ("Window ROW_NUMBER + Running SUM (200K rows)", """
statement ok
CREATE TABLE t AS SELECT (i % 100) AS p, i AS o, (i % 1000) AS v FROM range(200000) r(i);

query I
SELECT count(*) FROM (SELECT row_number() OVER (PARTITION BY p ORDER BY o) AS rn, sum(v) OVER (PARTITION BY p ORDER BY o ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS rs FROM t) WHERE rn = 2000;
----
100
"""),
]


def run_bench(binary, path, rounds, cores=""):
    times = []
    ok = True
    cmd = ["taskset", "-c", cores, binary, path] if (cores and shutil.which("taskset")) else [binary, path]
    for _ in range(rounds):
        s = time.perf_counter()
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        times.append((time.perf_counter() - s) * 1000.0)
        if "[PASS]" not in p.stdout:
            ok = False
    return statistics.median(times), ok


def main():
    repo_root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description="Paired OLAP microbenchmarks for DuckBlood")
    ap.add_argument("--base", default="", help="Baseline duckblood-slt binary")
    ap.add_argument("--cand", default=str(repo_root / ".tmp/duckblood-slt"), help="Candidate duckblood-slt binary")
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--filter", default="", help="Substring filter on benchmark name")
    ap.add_argument("--cores", default="", help="Optional CPU core list for taskset (e.g. 0-3)")
    args = ap.parse_args()

    if not os.access(args.cand, os.X_OK):
        print(f"ERROR: candidate binary not executable: {args.cand}", file=sys.stderr)
        return 2
    paired = bool(args.base)
    if paired and not os.access(args.base, os.X_OK):
        print(f"ERROR: baseline binary not executable: {args.base}", file=sys.stderr)
        return 2

    selected = [b for b in BENCHMARKS if not args.filter or args.filter.lower() in b[0].lower()]
    if paired:
        print(f"{'Benchmark':50s} | {'Base ms':>8s} | {'Cand ms':>8s} | {'Speedup':>8s}")
        print("-" * 84)
    else:
        print(f"{'Benchmark':50s} | {'Cand ms':>8s} | {'Status':>8s}")
        print("-" * 74)

    for name, slt in selected:
        with tempfile.NamedTemporaryFile("w", suffix=".test", delete=False) as f:
            f.write(slt)
            path = f.name
        try:
            if paired:
                mb, okb = run_bench(args.base, path, args.rounds, args.cores)
                mc, okc = run_bench(args.cand, path, args.rounds, args.cores)
                sp = mb / max(0.01, mc)
                tag = "" if (okb and okc) else f" (ok={okb}/{okc})"
                print(f"{name:50s} | {mb:8.1f} | {mc:8.1f} | {sp:7.2f}x{tag}")
            else:
                mc, okc = run_bench(args.cand, path, args.rounds, args.cores)
                print(f"{name:50s} | {mc:8.1f} | {'PASS' if okc else 'FAIL':>8s}")
        finally:
            os.unlink(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
