#!/usr/bin/env bash
set -euo pipefail

bin=$(realpath "${1:?pass full DuckBlood application binary}")
mode=${2:-url-overlay}
case "$mode" in
    raw|url-overlay) ;;
    *) printf 'Unknown fixture connection mode: %s\n' "$mode" >&2; exit 2 ;;
esac
out=$(mktemp -d /tmp/opencode/duckblood-postgres-live-XXXXXX)
printf 'PostgreSQL artifacts: %s\n' "$out"
printf 'Fixture connection mode: %s\n' "$mode" | tee "$out/fixture-mode.log"
port=$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])')
export PGHOST=127.0.0.1 PGPORT="$port" PGUSER=duckblood_test PGDATABASE=postgresscanner
unset PGSERVICE PGSERVICEFILE PGOPTIONS PGPASSWORD
initdb -D "$out/data" --username="$PGUSER" --auth-local=trust --auth-host=trust \
    --locale=C --encoding=UTF8 --no-sync > "$out/init.log"
pg_ctl -D "$out/data" -l "$out/server.log" -o "-h 127.0.0.1 -p $port -k $out" -w start
trap 'pg_ctl -D "$out/data" -m fast -w stop > "$out/stop.log"' EXIT

createdb --maintenance-db=postgres "$PGDATABASE"
psql -X -v ON_ERROR_STOP=1 > "$out/setup.log" <<'SQL'
CREATE TABLE parity_probe(id BIGINT, name text, amount numeric(22,2));
INSERT INTO parity_probe VALUES
    (1,'alpha',18.50),(2,'bravo',NULL),(3,'charlie',-20.25),(4,'wide',9007199254740993.00);
SQL
projection='id,name,amount'
remote="SELECT $projection FROM public.parity_probe ORDER BY id"
psql -X --csv -v ON_ERROR_STOP=1 -c "$remote" > "$out/postgres.csv"

uri="postgresql://$PGUSER@127.0.0.1:$port/$PGDATABASE?sslmode=disable"
dsn="host=127.0.0.1 port=$port user=$PGUSER dbname=$PGDATABASE sslmode=disable"
probe() {
    local name=$1 sql=$2 rc=0
    timeout 10 "$bin" --format csv -c "$sql" > "$out/$name.csv" 2> "$out/$name.err" || rc=$?
    if (( rc == 0 )); then diff -u "$out/postgres.csv" "$out/$name.csv" > "$out/$name.diff" || rc=$?; fi
    printf '%s\n' "$rc" > "$out/$name.exit"
    printf '%s: %s\n' "$name" "$rc"
    if (( rc != 0 )); then cat "$out/$name.err"; cat "$out/$name.diff" 2>/dev/null || true; fi
}
probe query-url "SELECT $projection FROM postgres_query('$uri','$remote') ORDER BY id"
probe attach-url "ATTACH '$uri' AS pg (TYPE POSTGRES, READ_ONLY); SELECT $projection FROM pg.public.parity_probe ORDER BY id"
probe attach-dsn "ATTACH '$dsn' AS pg (TYPE POSTGRES, READ_ONLY); SELECT $projection FROM pg.public.parity_probe ORDER BY id"
probe attach-libpq-env "ATTACH 'dbname=$PGDATABASE' AS pg (TYPE POSTGRES, READ_ONLY); SELECT $projection FROM pg.public.parity_probe ORDER BY id"

cat > "$out/live.test" <<SLT
test-env POSTGRES_TEST_DATABASE_AVAILABLE 1

require postgres_scanner

require-env POSTGRES_TEST_DATABASE_AVAILABLE

statement ok
ATTACH '$uri' AS pg (TYPE POSTGRES, READ_ONLY)

query IT
SELECT id,name FROM pg.public.parity_probe ORDER BY id
----
1	alpha
2	bravo
3	charlie
4	wide
SLT
status=0
timeout 15 "$bin" --slt "$out/live.test" --slt-verbose > "$out/slt.log" 2>&1 || status=$?
if (( status == 0 )); then grep -q '^\[PASS\]' "$out/slt.log" || status=1; fi
printf '%s\n' "$status" > "$out/slt.exit"
cat "$out/slt.log"

upstream=$(realpath .tmp/upstream-ext/duckdb-postgres/test)
psql -X -v ON_ERROR_STOP=1 -f "$upstream/other.sql" -f "$upstream/all_pg_types.sql" \
    > "$out/fixture-setup.log"
mkdir "$out/fixtures"
for file in \
    scanner/{count_star,nulls,interval,arrays,postgres_query}.test \
    storage/{attach_describe,attach_case_sensitive_tables,attach_defaults,attach_read_only}.test \
    remote_pushdown/basic_remote_pushdown.test; do
    name=${file##*/}
    # The local runner takes require-env from fixture directives.
    {
        printf 'test-env POSTGRES_TEST_DATABASE_AVAILABLE 1\n\n'
        if [[ "$mode" == raw ]]; then
            cat "$upstream/sql/$file"
        else
            sed "s|'dbname=postgresscanner'|'$uri'|g" "$upstream/sql/$file"
        fi
    } > "$out/fixtures/$name"
    status=0
    timeout 15 "$bin" --slt "$out/fixtures/$name" --slt-verbose --slt-strict-errors \
        > "$out/$name.log" 2>&1 || status=$?
    if (( status == 0 )); then grep -q '^\[PASS\]' "$out/$name.log" || status=1; fi
    printf '%s\n' "$status" > "$out/$name.exit"
    grep -m1 '^\[' "$out/$name.log" || true
done
awk '$0 != "0" { bad = 1 } END { exit bad }' "$out"/*.exit
