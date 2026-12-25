#!/usr/bin/env python3
"""Pinned-core multi-round A/B & DuckDB benchmark harness for DuckBlood.

Verifies exact result equality against DuckDB BEFORE reporting timings, pins every
process to explicit CPU cores via `taskset`, and optionally applies Linux glibc
2 MiB THP + large-heap tunables (`--thp`).
"""
import argparse
import os
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

QUERIES = [
    ("agg_i64_low_card_500k",
     "WITH t AS (SELECT (i % 1000) AS k, i AS v, (i * 0.5)::DOUBLE AS d FROM range(500000) r(i)) "
     "SELECT count(*) FROM (SELECT k, count(*), sum(v), avg(d), min(v), max(v) FROM t GROUP BY k);"),
    ("agg_i64_high_card_300k",
     "WITH t AS (SELECT (i % 50000) AS k, i AS v FROM range(300000) r(i)) "
     "SELECT count(*) FROM (SELECT k, sum(v), count(*) FROM t GROUP BY k);"),
    ("agg_i64_runs_500k",
     "WITH t AS (SELECT (i / 16) AS k, i AS v FROM range(500000) r(i)) "
     "SELECT count(*), sum(s) FROM (SELECT k, sum(v) AS s FROM t GROUP BY k);"),
    ("agg_case_filter_500k",
     "WITH t AS (SELECT (i % 64) AS k, i AS v, (i % 4) AS f FROM range(500000) r(i)) "
     "SELECT count(*), sum(s1) FROM (SELECT k, "
     "sum(CASE WHEN f = 0 THEN v END) AS s1, "
     "count(CASE WHEN f = 0 THEN 1 END) AS c1, "
     "min(CASE WHEN f = 0 THEN v END) AS mn1, "
     "max(CASE WHEN f = 0 THEN v END) AS mx1 FROM t GROUP BY k);"),
    ("join_i64_200kx50k",
     "WITH r AS (SELECT i AS k, (i * 2) AS rv FROM range(50000) t(i)), "
     "l AS (SELECT (i % 50000) AS k, i AS lv FROM range(200000) t(i)) "
     "SELECT sum(l.lv + r.rv) FROM l JOIN r ON l.k = r.k;"),
    ("join_selective_400kx5k",
     "WITH r AS (SELECT (i * 10) AS k, i AS rv FROM range(5000) t(i)), "
     "l AS (SELECT i AS k, i AS lv FROM range(400000) t(i)) "
     "SELECT count(*) FROM l JOIN r ON l.k = r.k;"),
    ("topn_i64_500k",
     "WITH t AS (SELECT ((i * 2654435761) % 500000) AS k, i AS v FROM range(500000) r(i)) "
     "SELECT sum(k) FROM (SELECT k, v FROM t ORDER BY k DESC LIMIT 20);"),
    ("window_200k",
     "WITH t AS (SELECT (i % 100) AS p, i AS o, (i % 1000) AS v FROM range(200000) r(i)) "
     "SELECT count(*) FROM (SELECT row_number() OVER (PARTITION BY p ORDER BY o) AS rn, "
     "sum(v) OVER (PARTITION BY p ORDER BY o ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS rs "
     "FROM t) WHERE rn = 2000;"),
]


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


def wrap_taskset(cmd: list[str], cores: str) -> list[str]:
    if cores and shutil.which("taskset"):
        return ["taskset", "-c", cores, *cmd]
    return cmd


def time_cmd(cmd: list[str], env: dict[str, str], rounds: int):
    times = []
    out_ref = None
    for _ in range(rounds):
        t0 = time.perf_counter()
        p = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=120)
        dt = (time.perf_counter() - t0) * 1000.0
        if p.returncode != 0:
            return None, f"ERR({p.returncode}): {(p.stderr or p.stdout).strip()[:120]}"
        out = p.stdout.strip()
        if out_ref is None:
            out_ref = out
        times.append(dt)
    return statistics.median(times), out_ref


def main():
    repo_root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description="Pinned-core A/B and DuckDB benchmark harness")
    ap.add_argument("--bin", default=str(repo_root / ".tmp/duckblood"))
    ap.add_argument("--base", default="", help="Optional baseline DuckBlood binary for A/B")
    ap.add_argument("--duckdb", default="")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--cores", default="0-3", help="CPU list for taskset (empty disables pinning)")
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--thp", action="store_true", help="Enable Linux GLIBC_TUNABLES 2 MiB THP")
    ap.add_argument("--filter", default="")
    args = ap.parse_args()

    if not os.access(args.bin, os.X_OK):
        print(f"ERROR: candidate binary not executable: {args.bin}", file=sys.stderr)
        return 2
    duckdb_bin = args.duckdb or find_duckdb()

    env = os.environ.copy()
    if args.thp:
        env["GLIBC_TUNABLES"] = "glibc.malloc.hugetlb=1:glibc.malloc.top_pad=67108864:glibc.malloc.mmap_threshold=33554432"

    selected = [q for q in QUERIES if not args.filter or args.filter.lower() in q[0].lower()]
    print(f"Pinned cores={args.cores or 'none'} threads={args.threads} rounds={args.rounds} thp={args.thp}")
    hdr = f"{'Query':26s} | {'Cand ms':>8s}"
    if args.base:
        hdr += f" | {'Base ms':>8s} | {'vs Base':>7s}"
    if duckdb_bin:
        hdr += f" | {'DuckDB':>8s} | {'Ratio':>7s}"
    hdr += " | Check"
    print(hdr)
    print("-" * len(hdr))

    mismatches = 0
    for name, sql in selected:
        t_sql = f"SET threads = {args.threads}; {sql}"
        cand_cmd = wrap_taskset([args.bin, "-csv", "-noheader", "-c", t_sql], args.cores)
        cand_ms, cand_out = time_cmd(cand_cmd, env, args.rounds)
        line = f"{name:26s} | {cand_ms:8.1f}" if cand_ms is not None else f"{name:26s} | {'FAIL':>8s}"

        check = "OK"
        if args.base:
            base_cmd = wrap_taskset([args.base, "-csv", "-noheader", "-c", t_sql], args.cores)
            base_ms, base_out = time_cmd(base_cmd, env, args.rounds)
            if base_ms is not None and cand_ms is not None:
                sp = base_ms / max(0.01, cand_ms)
                line += f" | {base_ms:8.1f} | {sp:6.2f}x"
                if base_out != cand_out:
                    check = "MISMATCH(base)"
                    mismatches += 1
            else:
                line += f" | {'FAIL':>8s} | {'-':>7s}"

        if duckdb_bin:
            ddb_cmd = wrap_taskset(
                [duckdb_bin, "-no-agent", "-csv", "-noheader", ":memory:", "-c", t_sql],
                args.cores,
            )
            ddb_ms, ddb_out = time_cmd(ddb_cmd, env, args.rounds)
            if ddb_ms is not None and cand_ms is not None:
                ratio = cand_ms / max(0.01, ddb_ms)
                line += f" | {ddb_ms:8.1f} | {ratio:6.2f}x"
                if ddb_out != cand_out:
                    check = f"MISMATCH({cand_out!r}!={ddb_out!r})"
                    mismatches += 1
            else:
                line += f" | {'FAIL':>8s} | {'-':>7s}"

        print(f"{line} | {check}")
    return 0 if mismatches == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
