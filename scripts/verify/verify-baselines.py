import argparse
import json
from pathlib import Path
import subprocess
import sys

parser = argparse.ArgumentParser()
parser.add_argument("binary")
parser.add_argument("output")
parser.add_argument("--regressions-only", action="store_true")
parser.add_argument("--xtask", default=".tmp/xtask")
parser.add_argument("--suite", action="append", default=[])
parser.add_argument("--baseline-dir", action="append", type=Path, default=[])
args = parser.parse_args()
tmp = Path(".tmp")
output = Path(args.output)
output.mkdir(parents=True, exist_ok=True)
baseline_dirs = args.baseline_dir or [
    tmp / name for name in ("w32-final-results3", "w33-final-results2")
]

def load(path):
    with path.open() as stream:
        return json.load(stream)

def nonpasses(report):
    return {entry["file"]: entry["status"] for entry in report["results"]}

def skips(report):
    files = report.get("skipped_files")
    if files is None:
        return set() if report["skip_files"] == 0 else None
    names = set(files)
    if len(names) != report["skip_files"]:
        sys.exit("Skip list does not match the reported skip count")
    return names

if args.regressions_only:
    roots = {
        "core-sql": tmp / "duckdb-upstream",
        "spatial": tmp / "upstream-ext/duckdb-spatial",
        "vss": tmp / "upstream-ext/duckdb-vss",
    }
    exit_code = 0
    for suite, upstream in roots.items():
        name = f"{suite}.json"
        baselines = [nonpasses(load(directory / name)) for directory in baseline_dirs]
        last_sweep = nonpasses(load(tmp / "w33-final-results3" / name))
        regressions = sorted(set(last_sweep) - set.intersection(*(set(report) for report in baselines)))
        print(f"\n{suite}: rerunning {len(regressions)} baseline regressions", flush=True)
        run = subprocess.run([
            args.xtask, "slt-sweep", "--bin", args.binary,
            "--upstream", str(upstream), "--files", ",".join(regressions), "--timeout", "30",
            "--batch", "1", "--workers", "4", "--show-fails", "40",
            "--out", str(output / name),
        ])
        if run.returncode:
            exit_code = run.returncode
            continue
        result = load(output / name)
        exit_code |= int(result["pass_files"] != len(regressions))
    sys.exit(exit_code)

suite_names = (
    [f"{suite}.json" for suite in args.suite]
    if args.suite
    else sorted(path.name for path in baseline_dirs[0].glob("*.json"))
)
candidate = {name: load(output / name) for name in suite_names}
exit_code = 0
for directory in baseline_dirs:
    totals = {"fixes": 0, "FAIL": 0, "TO": 0, "SKIP": 0, "CRASH": 0}
    skip_counts_only = []
    skip_increased = False
    print(f"\nComparison with {directory}:")
    for name in suite_names:
        before = load(directory / name)
        after = candidate[name]
        if before["tot_files"] != after["tot_files"]:
            sys.exit(f"{name}: file count changed ({before['tot_files']} → {after['tot_files']})")
        old, new = nonpasses(before), nonpasses(after)
        old_skips, new_skips = skips(before), skips(after)
        if old_skips is not None and new_skips is not None:
            old.update(dict.fromkeys(old_skips, "SKIP"))
            new.update(dict.fromkeys(new_skips, "SKIP"))
        else:
            skip_counts_only.append(Path(name).stem)
            if new_skips is not None:
                # Exclude old failures that now skip from the count of fixes.
                new.update(dict.fromkeys(new_skips & old.keys(), "SKIP"))
        if after["skip_files"] != before["skip_files"]:
            print(f"  {Path(name).stem}: skips {before['skip_files']} → {after['skip_files']}")
            skip_increased |= after["skip_files"] > before["skip_files"]
        totals["fixes"] += len(old.keys() - new.keys())
        for file in sorted(new.keys() - old.keys()):
            print(f"  {new[file]:5} {Path(name).stem:16} {file}")
            totals[new[file]] += 1
        if after["crash_count"]:
            exit_code = 1
    print(
        f"  passes {sum(v['pass_files'] for v in candidate.values())}, "
        f"fixes {totals['fixes']}, assertion regressions {totals['FAIL']}, "
        f"new baseline-pass timeouts {totals['TO']}, known new baseline-pass skips {totals['SKIP']}, "
        f"new baseline-pass crashes {totals['CRASH']}"
    )
    if skip_counts_only:
        print(f"  Old-format reports allow only skip-count comparison: {', '.join(skip_counts_only)}")
    exit_code |= int(skip_increased)
    exit_code |= int(any(totals[status] for status in ("FAIL", "TO", "SKIP", "CRASH")))
sys.exit(exit_code)
