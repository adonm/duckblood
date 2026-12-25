#!/usr/bin/env python3
"""Fast parallel upstream DuckDB SQLLogicTest runner with baseline diffing."""
import argparse
import concurrent.futures
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

RE_LINE = re.compile(r"^\[(PASS|FAIL|SKIP)\]\s+.*:\s+(\d+)/(\d+)\s*$")


def run_one(args):
    rel, root, upstream, binary, timeout_s = args
    fpath = str(root / rel)
    cat = rel.split(os.sep)[0]
    try:
        p = subprocess.run(
            [binary, fpath],
            cwd=upstream,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout_s,
        )
        passed = failed = 0
        status = "CRASH" if p.returncode not in (0, 1) else "FAIL"
        failures = []
        for ln in p.stdout.splitlines():
            m = RE_LINE.match(ln)
            if m:
                status = m.group(1)
                passed = int(m.group(2))
                failed = int(m.group(3)) - passed
            elif ln.startswith("  ") and len(failures) < 5:
                failures.append(ln.strip()[:240])
        if status == "CRASH" and not failures:
            failures.append(f"rc={p.returncode}: {(p.stderr or p.stdout)[:200]}")
        return {
            "file": rel,
            "cat": cat,
            "status": status,
            "passed": passed,
            "failed": failed,
            "failures": failures,
        }
    except subprocess.TimeoutExpired:
        return {
            "file": rel,
            "cat": cat,
            "status": "TO",
            "passed": 0,
            "failed": 0,
            "failures": [f"TIMEOUT({timeout_s:.0f}s)"],
        }


def main():
    repo_root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description="Parallel DuckDB SLT sweep & baseline diff")
    ap.add_argument("--bin", default=str(repo_root / ".tmp/duckblood-slt"))
    ap.add_argument("--upstream", default=str(repo_root / ".tmp/duckdb-upstream"))
    ap.add_argument("--cat", default="", help="Comma-separated path prefixes under test/sql/")
    ap.add_argument("--files", default="", help="Comma-separated exact relative test paths")
    ap.add_argument("--timeout", type=float, default=15.0)
    ap.add_argument("--workers", type=int, default=min(10, os.cpu_count() or 4))
    ap.add_argument("--baseline", default="", help="Baseline JSON to diff against")
    ap.add_argument("--out", default="", help="Write JSON report to path")
    ap.add_argument("--show-fails", type=int, default=15)
    args = ap.parse_args()

    upstream = Path(args.upstream).resolve()
    sql_root = upstream / "test/sql"
    binary = str(Path(args.bin).resolve())
    if not sql_root.is_dir():
        print(f"ERROR: upstream test/sql not found at {sql_root}", file=sys.stderr)
        return 2
    if not os.access(binary, os.X_OK):
        print(f"ERROR: SLT binary not executable: {binary}", file=sys.stderr)
        return 2

    if args.files:
        tests = [f.strip().removeprefix("test/sql/") for f in args.files.split(",") if f.strip()]
    else:
        all_tests = sorted(str(p.relative_to(sql_root)) for p in sql_root.rglob("*.test") if p.is_file())
        if args.cat:
            prefixes = [c.strip().rstrip("/") for c in args.cat.split(",") if c.strip()]
            tests = [
                t for t in all_tests
                if any(t == p or t.startswith(p + "/") for p in prefixes)
            ]
        else:
            tests = all_tests

    if not tests:
        print("ERROR: matched 0 test files", file=sys.stderr)
        return 2

    t0 = time.time()
    work = [(rel, sql_root, str(upstream), binary, args.timeout) for rel in tests]
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        for r in ex.map(run_one, work):
            results.append(r)

    elapsed = time.time() - t0
    pass_files = sum(1 for r in results if r["status"] == "PASS")
    skip_files = sum(1 for r in results if r["status"] == "SKIP")
    to_files = sorted(r["file"] for r in results if r["status"] == "TO")
    crash_files = sorted(r["file"] for r in results if r["status"] == "CRASH")
    tot_pass = sum(r["passed"] for r in results)
    tot_fail = sum(r["failed"] for r in results)
    pct = 100.0 * tot_pass / max(1, tot_pass + tot_fail)

    report = {
        "elapsed_s": round(elapsed, 1),
        "tot_files": len(tests),
        "pass_files": pass_files,
        "skip_files": skip_files,
        "to_count": len(to_files),
        "crash_count": len(crash_files),
        "tot_pass": tot_pass,
        "tot_fail": tot_fail,
        "pct": round(pct, 2),
        "to_files": to_files,
        "crash_files": crash_files,
        "results": [r for r in results if r["status"] not in ("PASS", "SKIP")],
    }
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(report, indent=2))

    scope = args.cat or (f"{len(tests)} files" if args.files else "FULL")
    print(f"=== SLT SWEEP [{scope}] ({elapsed:.1f}s) ===")
    print(
        f"Files:      {pass_files}/{len(tests)} PASS, {skip_files} SKIP, "
        f"{len(to_files)} TO, {len(crash_files)} CRASH"
    )
    print(f"Assertions: {tot_pass}/{tot_pass + tot_fail} ({pct:.2f}%), {tot_fail} failed")

    if args.baseline and Path(args.baseline).is_file():
        base = json.load(open(args.baseline))
        test_set = set(tests)
        base_bad = {r["file"]: r["status"] for r in base["results"] if r["file"] in test_set}
        cur_bad = {r["file"]: r["status"] for r in report["results"]}
        fixed = sorted(f for f in base_bad if f not in cur_bad)
        regressed = sorted(f for f in cur_bad if f not in base_bad)
        print(f"Delta vs baseline: +{len(fixed)} fixed, -{len(regressed)} regressed (net {len(fixed) - len(regressed):+d})")
        for f in fixed[:30]:
            print(f"  + {f}")
        if len(fixed) > 30:
            print(f"  ... and {len(fixed) - 30} more fixed")
        if regressed:
            print(f"REGRESSED ({len(regressed)}):")
            for f in regressed[:30]:
                r = next(x for x in report["results"] if x["file"] == f)
                print(f"  - [{r['status']}] {f} :: {(r['failures'][0] if r['failures'] else '')[:140]}")
    elif args.show_fails > 0 and report["results"]:
        print(f"Top failures (showing up to {args.show_fails}):")
        for r in report["results"][: args.show_fails]:
            msg = r["failures"][0] if r["failures"] else ""
            print(f"  [{r['status']}] {r['file']} :: {msg[:140]}")

    return 1 if crash_files else 0


if __name__ == "__main__":
    raise SystemExit(main())
