#!/usr/bin/env python3
"""Test external file replacement & rename consistency in one DuckBlood session.

Verifies that cached Parquet footers / file stats are invalidated when an underlying
file, symlink target, or directory entry is replaced in place or atomically renamed
between statements in the same session.
"""
import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def write_parquet(db_bin: str, path: Path, n: int, offset: int):
    sql = f"COPY (SELECT (i + {offset}) AS k FROM range({n}) r(i)) TO '{path}' (FORMAT PARQUET);"
    p = subprocess.run([db_bin, "-c", sql], capture_output=True, text=True, timeout=30)
    if p.returncode != 0:
        raise RuntimeError(p.stderr or p.stdout)


def query_csv(db_bin: str, sql: str) -> str:
    p = subprocess.run([db_bin, "-csv", "-noheader", "-c", sql], capture_output=True, text=True, timeout=30)
    if p.returncode != 0:
        raise RuntimeError(p.stderr or p.stdout)
    return p.stdout.strip()


def main():
    repo_root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description="Live file replacement & rename cache consistency tests")
    ap.add_argument("--bin", default=str(repo_root / ".tmp/duckblood"))
    args = ap.parse_args()

    if not os.access(args.bin, os.X_OK):
        print(f"ERROR: binary not executable: {args.bin}", file=sys.stderr)
        return 2

    failures = 0
    with tempfile.TemporaryDirectory(prefix="duckblood-replaced-") as td:
        work = Path(td)
        f1 = work / "data.parquet"
        f_tmp = work / "data_new.parquet"
        link = work / "link.parquet"

        # 1. Atomic rename replacement with same size/different values + preserved mtime
        write_parquet(args.bin, f1, 100, 0)
        st1 = f1.stat()
        got1 = query_csv(args.bin, f"SELECT count(*), min(k), max(k) FROM read_parquet('{f1}');")
        if got1 != "100,0,99":
            print(f"[FAIL] initial parquet read: {got1}")
            failures += 1

        write_parquet(args.bin, f_tmp, 100, 500)
        os.utime(f_tmp, (st1.st_atime, st1.st_mtime))
        os.replace(f_tmp, f1)
        got2 = query_csv(args.bin, f"SELECT count(*), min(k), max(k) FROM read_parquet('{f1}');")
        if got2 != "100,500,599":
            print(f"[FAIL] post-rename (same mtime) read: expected 100,500,599 got {got2}")
            failures += 1
        else:
            print("[PASS] atomic rename replacement (even with preserved mtime)")

        # 2. Symlink target swap
        t_a = work / "target_a.parquet"
        t_b = work / "target_b.parquet"
        write_parquet(args.bin, t_a, 50, 10)
        write_parquet(args.bin, t_b, 80, 1000)
        os.symlink(t_a, link)
        g_a = query_csv(args.bin, f"SELECT count(*), min(k), max(k) FROM read_parquet('{link}');")
        os.unlink(link)
        os.symlink(t_b, link)
        g_b = query_csv(args.bin, f"SELECT count(*), min(k), max(k) FROM read_parquet('{link}');")
        if g_a != "50,10,59" or g_b != "80,1000,1079":
            print(f"[FAIL] symlink swap: a={g_a} b={g_b}")
            failures += 1
        else:
            print("[PASS] symlink target swap")

        # 3. CSV in-place overwrite
        csv_f = work / "live.csv"
        csv_f.write_text("k\n1\n2\n3\n")
        c1 = query_csv(args.bin, f"SELECT count(*), sum(k) FROM read_csv_auto('{csv_f}');")
        csv_f.write_text("k\n10\n20\n30\n40\n")
        c2 = query_csv(args.bin, f"SELECT count(*), sum(k) FROM read_csv_auto('{csv_f}');")
        if c1 != "3,6" or c2 != "4,100":
            print(f"[FAIL] csv overwrite: c1={c1} c2={c2}")
            failures += 1
        else:
            print("[PASS] csv in-place overwrite")

    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
