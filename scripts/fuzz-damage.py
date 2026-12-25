#!/usr/bin/env python3
"""Hostile / damaged file fuzzer for DuckBlood (Parquet, CSV, JSON, SQL).

Mutates valid seed files via truncation, byte flips, zeroed headers/footers, and
extreme integers. Every case must exit cleanly (result or SQL error) within the
timeout without crashing (signal), hanging, or OOMing.
"""
import argparse
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path


def mutate_bytes(rng: random.Random, data: bytes) -> tuple[str, bytes]:
    n = len(data)
    if n == 0:
        return "empty", b""
    kind = rng.choice(["truncate", "bitflip", "zero_head", "zero_tail", "ff_burst", "extreme_u32"])
    buf = bytearray(data)
    if kind == "truncate":
        cut = rng.randint(0, max(0, n - 1))
        return f"truncate@{cut}", bytes(buf[:cut])
    if kind == "bitflip":
        flips = rng.randint(1, min(8, n))
        for _ in range(flips):
            idx = rng.randint(0, n - 1)
            buf[idx] ^= 1 << rng.randint(0, 7)
        return f"bitflip({flips})", bytes(buf)
    if kind == "zero_head":
        span = min(n, rng.randint(4, 64))
        for i in range(span):
            buf[i] = 0
        return f"zero_head({span})", bytes(buf)
    if kind == "zero_tail":
        span = min(n, rng.randint(4, 64))
        for i in range(n - span, n):
            buf[i] = 0
        return f"zero_tail({span})", bytes(buf)
    if kind == "ff_burst":
        pos = rng.randint(0, n - 1)
        span = min(n - pos, rng.randint(2, 32))
        for i in range(pos, pos + span):
            buf[i] = 0xFF
        return f"ff@{pos}+{span}", bytes(buf)
    # extreme_u32
    if n >= 4:
        pos = rng.randint(0, n - 4)
        val = rng.choice([0x7FFFFFFF, 0xFFFFFFFF, 0x80000000])
        buf[pos:pos + 4] = val.to_bytes(4, "little")
    return "extreme_u32", bytes(buf)


def build_seeds(db_bin: str, work: Path) -> dict[str, bytes]:
    seeds = {}
    pq_path = work / "seed.parquet"
    csv_path = work / "seed.csv"
    json_path = work / "seed.json"
    setup_sql = f"""
COPY (SELECT i AS id, ('row_' || i::VARCHAR) AS name, (i * 1.25)::DOUBLE AS val FROM range(200) r(i))
  TO '{pq_path}' (FORMAT PARQUET);
COPY (SELECT i AS id, ('row_' || i::VARCHAR) AS name, (i * 1.25)::DOUBLE AS val FROM range(200) r(i))
  TO '{csv_path}' (FORMAT CSV, HEADER);
COPY (SELECT i AS id, ('row_' || i::VARCHAR) AS name, (i * 1.25)::DOUBLE AS val FROM range(200) r(i))
  TO '{json_path}' (FORMAT JSON);
"""
    p = subprocess.run([db_bin, "-c", setup_sql], capture_output=True, text=True, timeout=30)
    if p.returncode != 0:
        raise RuntimeError(f"failed to generate seed files: {p.stderr or p.stdout}")
    seeds["parquet"] = pq_path.read_bytes()
    seeds["csv"] = csv_path.read_bytes()
    seeds["json"] = json_path.read_bytes()
    return seeds


def run_case(db_bin: str, fmt: str, path: Path, timeout: int):
    if fmt == "parquet":
        sql = f"SELECT count(*) FROM read_parquet('{path}');"
    elif fmt == "csv":
        sql = f"SELECT count(*) FROM read_csv_auto('{path}');"
    else:
        sql = f"SELECT count(*) FROM read_json_auto('{path}');"
    try:
        p = subprocess.run([db_bin, "-c", sql], capture_output=True, text=True, timeout=timeout)
        if p.returncode < 0:
            return False, f"SIGNAL {-p.returncode}"
        if p.returncode >= 128:
            return False, f"SIGNAL {p.returncode - 128}"
        return True, "ok" if p.returncode == 0 else "sql_error"
    except subprocess.TimeoutExpired:
        return False, f"TIMEOUT>{timeout}s"


def main():
    repo_root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description="Damaged file fuzzer for DuckBlood")
    ap.add_argument("--bin", default=str(repo_root / ".tmp/duckblood"))
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--cases", type=int, default=120, help="Total mutated files across formats")
    ap.add_argument("--timeout", type=int, default=10)
    args = ap.parse_args()

    if not os.access(args.bin, os.X_OK):
        print(f"ERROR: binary not executable: {args.bin}", file=sys.stderr)
        return 2

    rng = random.Random(args.seed)
    with tempfile.TemporaryDirectory(prefix="duckblood-damage-") as td:
        work = Path(td)
        seeds = build_seeds(args.bin, work)
        fmts = ["parquet", "csv", "json"]
        ok_cnt = 0
        err_cnt = 0
        findings = []
        for idx in range(args.cases):
            fmt = fmts[idx % len(fmts)]
            desc, mutated = mutate_bytes(rng, seeds[fmt])
            fpath = work / f"case_{idx}.{fmt}"
            fpath.write_bytes(mutated)
            safe, status = run_case(args.bin, fmt, fpath, args.timeout)
            if not safe:
                findings.append((idx, fmt, desc, status))
                print(f"[FINDING] #{idx} {fmt} ({desc}): {status}")
            elif status == "ok":
                ok_cnt += 1
            else:
                err_cnt += 1
        print(f"=== fuzz-damage (seed={args.seed}, cases={args.cases}) ===")
        print(f"Clean results: {ok_cnt}, clean SQL errors: {err_cnt}, findings (crash/hang): {len(findings)}")
        return 0 if not findings else 1


if __name__ == "__main__":
    raise SystemExit(main())
