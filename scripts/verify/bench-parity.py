import re
import sys
from pathlib import Path

log = Path(sys.argv[1]).read_text()
rows = {}
for line in log.splitlines():
    fields = [field.strip() for field in line.split("|")]
    if len(fields) != 7 or fields[0] == "Query":
        continue
    name, cand_ms, base_ms, speedup, duckdb_ms, ratio, correctness = fields
    if name in rows:
        sys.exit(f"Duplicate benchmark: {name}")
    try:
        timings = tuple(map(float, (cand_ms, base_ms, duckdb_ms)))
    except ValueError:
        sys.exit(f"Incomplete timing: {name}")
    if not all(0 < ms < float("inf") for ms in timings):
        sys.exit(f"Invalid timing: {name}")
    if not all(re.fullmatch(r"[0-9]+\.[0-9]{2}x", v) for v in (speedup, ratio)):
        sys.exit(f"Missing comparison ratio: {name}")
    rows[name] = correctness, float(speedup[:-1]), float(ratio[:-1])

if len(rows) != 8:
    sys.exit(f"Expected eight comparisons; got {len(rows)}")

incorrect = [name for name, (status, _, _) in rows.items() if status != "OK"]
slower_baseline = [name for name, (_, speedup, _) in rows.items() if speedup < 1]
slower_duckdb = [name for name, (_, _, ratio) in rows.items() if ratio > 1]
print(f"Result parity: {len(rows) - len(incorrect)}/{len(rows)} matched.")
print("Slower median than Wave 31: " + (", ".join(slower_baseline) or "none"))
print("Slower median than DuckDB: " + (", ".join(slower_duckdb) or "none"))
sys.exit(bool(incorrect or slower_baseline or slower_duckdb))