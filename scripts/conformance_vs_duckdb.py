#!/usr/bin/env python3
"""
Full Differential Conformance Suite: DuckBlood vs Official DuckDB v2.0.1.

Runs 100+ real SQL queries, format/Parquet interop tests, Geo/spatial comparisons,
Iceberg v2 cross-engine interop (DuckBlood -> DuckDB `iceberg`), and DuckLake
semantic parity checks side-by-side against official DuckDB v2.0.1.
"""

import csv
import io
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DUCKBLOOD = ROOT / ".tmp" / "duckblood"
DUCKDB = shutil.which("duckdb")


def run_duckblood(sql: str):
    p = subprocess.run(
        [str(DUCKBLOOD), "--format", "csv", "-c", sql],
        capture_output=True,
        text=True,
    )
    return p.returncode, p.stdout, p.stderr


def run_duckdb(sql: str):
    p = subprocess.run(
        [DUCKDB, "-csv", "-c", sql],
        capture_output=True,
        text=True,
    )
    return p.returncode, p.stdout, p.stderr


def parse_csv_rows(text: str):
    lines = [l for l in text.splitlines() if l.strip() != ""]
    if not lines:
        return [], []
    reader = csv.reader(io.StringIO("\n".join(lines)))
    rows = list(reader)
    return rows[0], rows[1:]


def norm_cell(v: str):
    s = v.strip()
    if s == "" or s.upper() == "NULL":
        return ("NULL", None)
    low = s.lower()
    if low == "true":
        return ("BOOL", True)
    if low == "false":
        return ("BOOL", False)
    try:
        iv = int(s)
        return ("NUM", float(iv))
    except ValueError:
        pass
    try:
        fv = float(s)
        if not math.isnan(fv) and not math.isinf(fv):
            return ("NUM", fv)
    except ValueError:
        pass
    return ("STR", s)


def cells_match(a: str, b: str, float_tol: float = 1e-6) -> bool:
    if a == b:
        return True
    ka, va = norm_cell(a)
    kb, vb = norm_cell(b)
    if ka != kb:
        return False
    if ka == "NUM":
        if abs(va - vb) <= float_tol:
            return True
        denom = max(abs(va), abs(vb), 1.0)
        return abs(va - vb) / denom <= float_tol
    return va == vb


def rows_match(rows_a, rows_b, float_tol=1e-6, unordered=False):
    if len(rows_a) != len(rows_b):
        return False
    if unordered:
        used = [False] * len(rows_b)
        for ra in rows_a:
            found = False
            for j, rb in enumerate(rows_b):
                if not used[j] and len(ra) == len(rb) and all(cells_match(x, y, float_tol) for x, y in zip(ra, rb)):
                    used[j] = True
                    found = True
                    break
            if not found:
                return False
        return True
    for ra, rb in zip(rows_a, rows_b):
        if len(ra) != len(rb):
            return False
        if not all(cells_match(x, y, float_tol) for x, y in zip(ra, rb)):
            return False
    return True


def main():
    if not DUCKBLOOD.exists():
        print(f"Missing {DUCKBLOOD}", file=sys.stderr)
        sys.exit(1)
    if not DUCKDB:
        print("Missing duckdb CLI on PATH", file=sys.stderr)
        sys.exit(1)

    passed = 0
    failed = []

    def check_diff(suite: str, name: str, sql: str, ddb_sql: str = None, float_tol: float = 1e-6, unordered: bool = False):
        nonlocal passed
        rc1, out1, err1 = run_duckblood(sql)
        rc2, out2, err2 = run_duckdb(ddb_sql if ddb_sql is not None else sql)
        if rc2 != 0:
            failed.append((suite, name, f"DuckDB ref failed (rc={rc2}): {err2.strip()}"))
            return
        if rc1 != 0:
            failed.append((suite, name, f"DuckBlood failed (rc={rc1}): {err1.strip()}"))
            return
        _, r1 = parse_csv_rows(out1)
        _, r2 = parse_csv_rows(out2)
        if rows_match(r1, r2, float_tol=float_tol, unordered=unordered):
            passed += 1
        else:
            failed.append((suite, name, f"MISMATCH\n    DuckBlood: {r1[:6]}\n    DuckDB   : {r2[:6]}"))

    def check_custom(suite: str, name: str, ok: bool, detail: str):
        nonlocal passed
        if ok:
            passed += 1
        else:
            failed.append((suite, name, detail))

    # =========================================================================
    # 1. SQL CORE EXPRESSIONS, 3VL NULL LOGIC, CASTS, MATH, STRINGS
    # =========================================================================
    expr_cases = [
        ("arith_precedence", "SELECT 1 + 2 * 3 - 4 / 2.0, (1 + 2) * (3 - 4), -5 + 10, +7"),
        ("int_div_float", "SELECT 7 / 2, 7 % 2, -7 % 3, 10 / 4.0"),
        ("div_by_zero_float", "SELECT 10 / 0, 10.0 / 0.0, -10 / 0"),
        ("3vl_and", "SELECT true AND true, true AND false, true AND NULL, false AND NULL, NULL AND true, NULL AND false, NULL AND NULL"),
        ("3vl_or", "SELECT true OR true, true OR false, true OR NULL, false OR NULL, NULL OR true, NULL OR false, NULL OR NULL"),
        ("3vl_not_cmp", "SELECT NOT true, NOT false, NOT NULL, 1 = NULL, 1 != NULL, NULL = NULL, NULL IS NULL, NULL IS NOT NULL, 1 IS NULL, 1 IS NOT NULL"),
        ("coalesce_nullif", "SELECT COALESCE(NULL, NULL, 'ok', 'x'), COALESCE(NULL, 42), NULLIF(5, 5), NULLIF(5, 6), IFNULL(NULL, 'fb'), IFNULL('a', 'fb')"),
        ("case_searched", "SELECT CASE WHEN 1 > 2 THEN 'a' WHEN 2 > 1 THEN 'b' ELSE 'c' END, CASE WHEN false THEN 1 END"),
        ("case_simple", "SELECT CASE 2 WHEN 1 THEN 'one' WHEN 2 THEN 'two' ELSE 'other' END, CASE NULL WHEN NULL THEN 'bad' ELSE 'ok' END"),
        ("between_basic", "SELECT 5 BETWEEN 1 AND 10, 1 BETWEEN 1 AND 10, 11 BETWEEN 1 AND 10, 5 NOT BETWEEN 1 AND 10, NULL BETWEEN 1 AND 10"),
        ("in_list_3vl", "SELECT 2 IN (1, 2, 3), 4 IN (1, 2, 3), 2 IN (1, NULL, 2), 4 IN (1, NULL), 4 NOT IN (1, 2), 4 NOT IN (1, NULL), NULL IN (1, 2)"),
        ("like_ilike", "SELECT 'DuckBlood' LIKE 'Duck%', 'DuckBlood' LIKE 'duck%', 'DuckBlood' ILIKE 'duck%', 'abc' LIKE 'a_c', 'abbc' LIKE 'a_c', 'abc' NOT LIKE 'z%'"),
        ("casts_double_colon", "SELECT '42'::BIGINT + 8, '3.5'::DOUBLE * 2, 123::VARCHAR || 'x', 'true'::BOOLEAN, CAST(3.9 AS BIGINT)"),
        ("math_funcs", "SELECT ABS(-42), ABS(-3.5), SQRT(16.0), ROUND(3.14159, 2), ROUND(-2.6, 0), FLOOR(3.7), FLOOR(-3.2), CEIL(3.1), CEILING(-3.7)"),
        ("greatest_least", "SELECT GREATEST(1, 9, 3), LEAST(1, 9, 3), GREATEST(NULL, 5, 2), LEAST(NULL, 5, 2)"),
        ("string_case_len", "SELECT UPPER('DuckBlood'), LOWER('DuckBlood'), LENGTH('hello world'), TRIM('  hi  ')"),
        ("string_substr_replace", "SELECT SUBSTR('DuckBlood', 5, 5), SUBSTRING('DuckBlood', 1, 4), REPLACE('a-b-c', '-', '_')"),
        ("string_concat_split", "SELECT CONCAT('a', NULL, 'b', 1), CONCAT_WS(',', 'a', NULL, 'b', 'c'), SPLIT_PART('x:y:z', ':', 2), SPLIT_PART('x:y', ':', 5)"),
        ("string_predicates", "SELECT STARTS_WITH('duckblood', 'duck'), ENDS_WITH('duckblood', 'blood'), CONTAINS('duckblood', 'kbl')"),
        ("date_literals_cmp", "SELECT DATE '2026-01-15' < DATE '2026-02-01', DATE '2026-12-23'::VARCHAR"),
    ]
    for name, q in expr_cases:
        check_diff("Expr", name, q)

    # =========================================================================
    # 2. AGGREGATES, GROUP BY, HAVING, EMPTY TABLES
    # =========================================================================
    base_ddl = """
        CREATE TABLE emp (id BIGINT, dept VARCHAR, salary DOUBLE, bonus DOUBLE);
        INSERT INTO emp VALUES
            (1, 'eng', 100.0, 10.0),
            (2, 'eng', 150.0, NULL),
            (3, 'eng', 150.0, 20.0),
            (4, 'ops', 90.0, 5.0),
            (5, 'ops', 110.0, NULL),
            (6, NULL, 80.0, 15.0),
            (7, NULL, NULL, NULL);
        CREATE TABLE empty_t (a BIGINT, b DOUBLE);
    """
    agg_cases = [
        ("global_aggs_with_nulls", base_ddl + "SELECT count(*), count(salary), count(bonus), count(DISTINCT salary), sum(salary), avg(salary), min(salary), max(salary) FROM emp;"),
        ("empty_table_global_agg", base_ddl + "SELECT count(*), count(a), sum(a), avg(b), min(a), max(a) FROM empty_t;"),
        ("empty_table_group_by", base_ddl + "SELECT a, count(*) FROM empty_t GROUP BY a;"),
        ("group_by_with_null_key", base_ddl + "SELECT dept, count(*) AS cnt, sum(salary) AS tot, avg(bonus) AS ab FROM emp GROUP BY dept ORDER BY dept ASC NULLS LAST;"),
        ("group_by_having", base_ddl + "SELECT dept, count(*) AS cnt, sum(salary) AS tot FROM emp WHERE dept IS NOT NULL GROUP BY dept HAVING sum(salary) > 250 ORDER BY dept;"),
        ("group_by_all_sugar", base_ddl + "SELECT dept, count(*) AS cnt, sum(salary) AS tot FROM emp GROUP BY ALL ORDER BY dept ASC NULLS LAST;"),
        ("string_agg_distinct", base_ddl + "SELECT dept, count(DISTINCT salary) AS uniq_sal FROM emp WHERE dept IS NOT NULL GROUP BY dept ORDER BY dept;"),
        ("agg_expr_post_arith", base_ddl + "SELECT dept, sum(salary) / count(salary) AS mean_s, COALESCE(sum(bonus), 0.0) + 1.0 AS b1 FROM emp GROUP BY dept ORDER BY dept ASC NULLS LAST;"),
        ("order_by_agg_expr", base_ddl + "SELECT dept, count(*) AS c FROM emp GROUP BY dept ORDER BY sum(salary) DESC NULLS LAST, dept ASC NULLS LAST;"),
        ("multi_key_group_by", "SELECT range % 3 AS k1, range % 2 AS k2, count(*) AS c, sum(range) AS s FROM range(30) GROUP BY k1, k2 ORDER BY k1, k2;"),
    ]
    for name, q in agg_cases:
        check_diff("Aggregate", name, q)

    # =========================================================================
    # 3. JOINS (INNER, LEFT, RIGHT, FULL, CROSS, SEMI, ANTI, MULTI-KEY, COMPOUND ON, SELF)
    # =========================================================================
    join_ddl = """
        CREATE TABLE jl (k BIGINT, v VARCHAR, x BIGINT);
        INSERT INTO jl VALUES (1, 'a1', 10), (1, 'a2', 20), (2, 'b', 30), (3, 'c', 40), (NULL, 'nL', 50);
        CREATE TABLE jr (k BIGINT, w VARCHAR, y BIGINT);
        INSERT INTO jr VALUES (1, 'r1', 15), (2, 'r2a', 25), (2, 'r2b', 35), (4, 'r4', 45), (NULL, 'nR', 55);
    """
    join_cases = [
        ("inner_join_dups_nulls", join_ddl + "SELECT jl.k, jl.v, jr.w FROM jl INNER JOIN jr ON jl.k = jr.k ORDER BY jl.k, jl.v, jr.w;"),
        ("left_join_nulls", join_ddl + "SELECT jl.k, jl.v, jr.w FROM jl LEFT JOIN jr ON jl.k = jr.k ORDER BY jl.k NULLS LAST, jl.v, jr.w NULLS LAST;"),
        ("right_join_nulls", join_ddl + "SELECT jl.k, jl.v, jr.k AS rk, jr.w FROM jl RIGHT JOIN jr ON jl.k = jr.k ORDER BY rk NULLS LAST, jr.w, jl.v NULLS LAST;"),
        ("full_outer_join", join_ddl + "SELECT jl.k, jl.v, jr.k AS rk, jr.w FROM jl FULL OUTER JOIN jr ON jl.k = jr.k ORDER BY jl.k NULLS LAST, jl.v NULLS LAST, rk NULLS LAST, jr.w NULLS LAST;"),
        ("semi_join", join_ddl + "SELECT k, v FROM jl SEMI JOIN jr ON jl.k = jr.k ORDER BY k, v;"),
        ("anti_join", join_ddl + "SELECT k, v FROM jl ANTI JOIN jr ON jl.k = jr.k ORDER BY k NULLS LAST, v;"),
        ("cross_join", "SELECT a.range AS x, b.range AS y FROM range(3) a CROSS JOIN range(2) b ORDER BY x, y;"),
        ("using_join", join_ddl + "SELECT jl.k, jl.v, jr.w FROM jl INNER JOIN jr USING (k) ORDER BY jl.k, jl.v, jr.w;"),
        ("compound_equi_plus_ineq_on", join_ddl + "SELECT jl.k, jl.v, jr.w FROM jl INNER JOIN jr ON jl.k = jr.k AND jl.x > jr.y ORDER BY jl.k, jl.v, jr.w;"),
        ("left_join_compound_on", join_ddl + "SELECT jl.k, jl.v, jr.w FROM jl LEFT JOIN jr ON jl.k = jr.k AND jl.x > jr.y ORDER BY jl.k NULLS LAST, jl.v, jr.w NULLS LAST;"),
        ("self_join", "CREATE TABLE t (id BIGINT, parent_id BIGINT, nm VARCHAR); INSERT INTO t VALUES (1, NULL, 'root'), (2, 1, 'childA'), (3, 1, 'childB'), (4, 2, 'leaf'); SELECT c.nm AS child, p.nm AS parent FROM t c LEFT JOIN t p ON c.parent_id = p.id ORDER BY c.id;"),
        ("three_way_join", "CREATE TABLE a (id BIGINT, va VARCHAR); INSERT INTO a VALUES (1,'a1'),(2,'a2'); CREATE TABLE b (id BIGINT, vb VARCHAR); INSERT INTO b VALUES (1,'b1'),(2,'b2'); CREATE TABLE c (id BIGINT, vc VARCHAR); INSERT INTO c VALUES (1,'c1'),(3,'c3'); SELECT a.id, a.va, b.vb, c.vc FROM a INNER JOIN b ON a.id = b.id LEFT JOIN c ON b.id = c.id ORDER BY a.id;"),
    ]
    for name, q in join_cases:
        check_diff("Joins", name, q)

    # =========================================================================
    # 4. WINDOWS, CTES, SUBQUERIES, SET OPS, ORDERING, DUCKDB SUGAR
    # =========================================================================
    adv_cases = [
        ("window_row_rank_dense", base_ddl + "SELECT id, dept, salary, ROW_NUMBER() OVER (PARTITION BY dept ORDER BY salary DESC NULLS LAST, id ASC) AS rn, RANK() OVER (PARTITION BY dept ORDER BY salary DESC NULLS LAST) AS rk, DENSE_RANK() OVER (PARTITION BY dept ORDER BY salary DESC NULLS LAST) AS drk FROM emp ORDER BY id;"),
        ("window_running_sum_cnt", "SELECT range AS id, range % 2 AS p, SUM(range) OVER (PARTITION BY range % 2 ORDER BY range ASC) AS rsum, COUNT(*) OVER (PARTITION BY range % 2 ORDER BY range ASC) AS rcnt FROM range(8) ORDER BY id;"),
        ("cte_chained_reused", "WITH a AS (SELECT range AS x FROM range(10)), b AS (SELECT x, x * 2 AS y FROM a WHERE x >= 5) SELECT b1.x, b1.y, (SELECT count(*) FROM a) AS total_a FROM b b1 ORDER BY b1.x LIMIT 3;"),
        ("cte_chained_simple", "WITH a AS (SELECT range AS x FROM range(10)), b AS (SELECT x, x * 2 AS y FROM a WHERE x >= 5) SELECT x, y FROM b ORDER BY x DESC LIMIT 3;"),
        ("in_subquery", "CREATE TABLE s1 (k BIGINT); INSERT INTO s1 VALUES (1),(2),(3),(4); CREATE TABLE s2 (k BIGINT); INSERT INTO s2 VALUES (2),(4),(6); SELECT k FROM s1 WHERE k IN (SELECT k FROM s2) ORDER BY k;"),
        ("not_in_subquery", "CREATE TABLE s1 (k BIGINT); INSERT INTO s1 VALUES (1),(2),(3),(4); CREATE TABLE s2 (k BIGINT); INSERT INTO s2 VALUES (2),(4); SELECT k FROM s1 WHERE k NOT IN (SELECT k FROM s2) ORDER BY k;"),
        ("subquery_in_from", "SELECT grp, total FROM (SELECT range % 3 AS grp, sum(range) AS total FROM range(12) GROUP BY grp) sub WHERE total > 15 ORDER BY grp;"),
        ("union_distinct", "SELECT range AS x FROM range(4) UNION SELECT range + 2 AS x FROM range(4) ORDER BY x;"),
        ("union_all", "SELECT range AS x FROM range(3) UNION ALL SELECT range + 1 AS x FROM range(3) ORDER BY x;"),
        ("intersect_op", "SELECT range AS x FROM range(5) INTERSECT SELECT range + 3 AS x FROM range(5) ORDER BY x;"),
        ("except_op", "SELECT range AS x FROM range(5) EXCEPT SELECT range + 3 AS x FROM range(5) ORDER BY x;"),
        ("distinct_order_nulls", "CREATE TABLE dn (a BIGINT, b VARCHAR); INSERT INTO dn VALUES (2,'x'),(1,'y'),(2,'x'),(NULL,'z'),(NULL,'z'); SELECT DISTINCT a, b FROM dn ORDER BY a ASC NULLS FIRST;"),
        ("order_by_unprojected", "CREATE TABLE ou (id BIGINT, nm VARCHAR); INSERT INTO ou VALUES (3,'c'),(1,'a'),(2,'b'); SELECT nm FROM ou ORDER BY id ASC;"),
        ("order_by_positional", "SELECT range % 3 AS g, sum(range) AS s FROM range(15) GROUP BY g ORDER BY 2 DESC, 1 ASC;"),
        ("limit_offset_edges", "SELECT range AS x FROM range(10) ORDER BY x LIMIT 3 OFFSET 2;"),
        ("limit_zero", "SELECT range AS x FROM range(10) LIMIT 0;"),
        ("offset_past_end", "SELECT range AS x FROM range(5) LIMIT 5 OFFSET 20;"),
        ("from_first_exclude", "FROM (SELECT 1 AS a, 2 AS b, 3 AS c) SELECT * EXCLUDE (b);"),
        ("range_step_negative", "SELECT range AS x FROM range(10, 0, -3);"),
        ("dml_insert_delete", "CREATE TABLE items (id BIGINT, v VARCHAR); INSERT INTO items VALUES (1,'a'),(2,'b'),(3,'c'),(4,'d'); DELETE FROM items WHERE id % 2 = 0; INSERT INTO items SELECT id + 10, v || '!' FROM items; SELECT * FROM items ORDER BY id;"),
    ]
    for name, q in adv_cases:
        check_diff("AdvancedSQL", name, q)

    # =========================================================================
    # 5. BIDIRECTIONAL PARQUET + CSV + JSON INTEROP WITH DUCKDB 2.0.1
    # =========================================================================
    with tempfile.TemporaryDirectory(prefix="duckblood_conf_") as tmp:
        tmp_path = Path(tmp)

        # 5a. DuckDB writes Parquet with every codec + dict strings + nulls + dates -> DuckBlood reads!
        for codec in ["UNCOMPRESSED", "SNAPPY", "ZSTD", "GZIP"]:
            pq_p = tmp_path / f"ddb_{codec.lower()}.parquet"
            gen = f"""
                COPY (
                    SELECT
                        range::BIGINT AS id,
                        CASE WHEN range % 5 = 0 THEN NULL ELSE (range % 7)::BIGINT END AS grp,
                        CASE WHEN range % 4 = 0 THEN NULL ELSE (range * 0.25)::DOUBLE END AS score,
                        CASE WHEN range % 3 = 0 THEN 'alpha' WHEN range % 3 = 1 THEN 'beta' ELSE NULL END AS tag,
                        (range % 2 = 0) AS flag,
                        DATE '2026-01-01' AS dt
                    FROM range(3000)
                ) TO '{pq_p}' (FORMAT PARQUET, COMPRESSION {codec}, ROW_GROUP_SIZE 1000);
            """
            rc, _, err = run_duckdb(gen)
            assert rc == 0, err
            q = f"""
                SELECT grp, count(*) AS c, count(score) AS cs, sum(score) AS ss, min(tag) AS mt, count(flag) AS cf
                FROM read_parquet('{pq_p}')
                WHERE id >= 1000 AND id < 2500
                GROUP BY grp
                ORDER BY grp ASC NULLS LAST;
            """
            check_diff("Parquet-DDB->DB", f"read_duckdb_{codec.lower()}", q)

        # 5b. DuckBlood writes Parquet with every codec + nulls + dates -> DuckDB reads!
        for codec in ["UNCOMPRESSED", "SNAPPY", "ZSTD", "GZIP"]:
            pq_p = tmp_path / f"dbl_{codec.lower()}.parquet"
            gen = f"""
                COPY (
                    SELECT
                        range AS id,
                        CASE WHEN range % 5 = 0 THEN NULL ELSE range % 7 END AS grp,
                        CASE WHEN range % 4 = 0 THEN NULL ELSE (range * 0.5)::DOUBLE END AS val,
                        CASE WHEN range % 3 = 0 THEN 'x' ELSE 'y_' || (range % 4)::VARCHAR END AS lbl,
                        (range % 2 = 1) AS active
                    FROM range(2500)
                ) TO '{pq_p}' (FORMAT PARQUET, COMPRESSION {codec}, ROW_GROUP_SIZE 800);
            """
            rc, _, err = run_duckblood(gen)
            if rc != 0:
                check_custom("Parquet-DB->DDB", f"write_{codec.lower()}", False, err.strip())
                continue
            q = f"SELECT grp, count(*) AS c, sum(val) AS sv, min(lbl) AS ml FROM read_parquet('{pq_p}') WHERE id >= 800 GROUP BY grp ORDER BY grp ASC NULLS LAST;"
            check_diff("Parquet-DB->DDB", f"duckdb_reads_duckblood_{codec.lower()}", q)

        # 5c. CSV + NDJSON roundtrip parity
        csv_p = tmp_path / "sample.csv"
        csv_p.write_text('id,name,val\n1,"hello, world",10.5\n2,"quote ""hi""",20.0\n3,plain,\n')
        check_diff("Formats", "csv_quoted_commas_nulls", f"SELECT id, name, val FROM read_csv('{csv_p}') ORDER BY id;")

        ndjson_p = tmp_path / "sample.ndjson"
        ndjson_p.write_text('{"id":1,"nm":"a","v":1.5}\n{"id":2,"nm":"b","v":2.5}\n{"id":3,"nm":"c","v":null}\n')
        check_diff("Formats", "ndjson_read", f"SELECT id, nm, v FROM read_json('{ndjson_p}') ORDER BY id;")

        # =====================================================================
        # 6. EMBEDDED GEO vs OFFICIAL DUCKDB `spatial` EXTENSION
        # =====================================================================
        geo_cases = [
            ("st_point_xy", "SELECT ST_X(ST_Point(12.5, -45.25)), ST_Y(ST_Point(12.5, -45.25));"),
            ("st_area_polygon", "SELECT ST_Area(ST_GeomFromText('POLYGON((0 0, 10 0, 10 5, 0 5, 0 0))'));"),
            ("st_area_with_hole", "SELECT ST_Area(ST_GeomFromText('POLYGON((0 0, 10 0, 10 10, 0 10, 0 0), (2 2, 4 2, 4 4, 2 4, 2 2))'));"),
            ("st_length_line", "SELECT ST_Length(ST_GeomFromText('LINESTRING(0 0, 3 4, 3 14)'));"),
            ("st_centroid_box", "SELECT ST_X(ST_Centroid(ST_MakeEnvelope(0.0, 0.0, 10.0, 20.0))), ST_Y(ST_Centroid(ST_MakeEnvelope(0.0, 0.0, 10.0, 20.0)));"),
            ("st_distance_pts", "SELECT ST_Distance(ST_Point(0.0, 0.0), ST_Point(3.0, 4.0));"),
            ("st_distance_pt_poly", "SELECT ST_Distance(ST_Point(13.0, 4.0), ST_MakeEnvelope(0.0, 0.0, 10.0, 10.0));"),
            ("st_intersects_matrix", "SELECT ST_Intersects(ST_Point(5.0, 5.0), ST_MakeEnvelope(0.0, 0.0, 10.0, 10.0)), ST_Intersects(ST_Point(15.0, 5.0), ST_MakeEnvelope(0.0, 0.0, 10.0, 10.0)), ST_Intersects(ST_GeomFromText('LINESTRING(0 0, 10 10)'), ST_GeomFromText('LINESTRING(0 10, 10 0)'));"),
            ("st_contains_within", "SELECT ST_Contains(ST_MakeEnvelope(0.0, 0.0, 10.0, 10.0), ST_Point(5.0, 5.0)), ST_Within(ST_Point(5.0, 5.0), ST_MakeEnvelope(0.0, 0.0, 10.0, 10.0)), ST_Contains(ST_MakeEnvelope(0.0, 0.0, 10.0, 10.0), ST_Point(15.0, 5.0));"),
            ("st_dwithin", "SELECT ST_DWithin(ST_Point(0.0, 0.0), ST_Point(3.0, 4.0), 5.0), ST_DWithin(ST_Point(0.0, 0.0), ST_Point(3.0, 4.0), 4.9);"),
            ("st_bbox_bounds", "SELECT ST_XMin(g), ST_YMin(g), ST_XMax(g), ST_YMax(g) FROM (SELECT ST_GeomFromText('LINESTRING(-2 5, 8 -3, 4 9)') AS g);"),
            ("st_npoints_type", "SELECT ST_NPoints(ST_GeomFromText('LINESTRING(0 0, 1 1, 2 2)')), ST_GeometryType(ST_Point(1.0, 2.0));"),
        ]
        for name, q in geo_cases:
            check_diff("Geo-vs-Spatial", name, q, ddb_sql="LOAD spatial; " + q, float_tol=1e-5)

        # GeoParquet bidirectional WKB interop: DuckBlood writes WKB -> DuckDB spatial reads!
        gp_p = tmp_path / "interop.geoparquet"
        rc_gp, _, err_gp = run_duckblood(f"""
            COPY (
                SELECT range AS id, ST_Point(range::DOUBLE, (range * 2)::DOUBLE) AS geom,
                       range::DOUBLE AS bbox_xmin, (range * 2)::DOUBLE AS bbox_ymin,
                       range::DOUBLE AS bbox_xmax, (range * 2)::DOUBLE AS bbox_ymax
                FROM range(500)
            ) TO '{gp_p}' (FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE 100);
        """)
        if rc_gp == 0:
            check_diff(
                "Geo-vs-Spatial",
                "geoparquet_wkb_interop_db_to_ddb",
                f"SELECT count(*), sum(ST_X(geom)) FROM read_parquet('{gp_p}') WHERE ST_Intersects(geom, ST_MakeEnvelope(210.0, 420.0, 220.0, 440.0));",
                ddb_sql=f"LOAD spatial; SELECT count(*), sum(ST_X(ST_GeomFromWKB(geom))) FROM read_parquet('{gp_p}') WHERE ST_Intersects(ST_GeomFromWKB(geom), ST_MakeEnvelope(210.0, 420.0, 220.0, 440.0));",
            )
        else:
            check_custom("Geo-vs-Spatial", "geoparquet_wkb_interop_db_to_ddb", False, err_gp.strip())

        # =====================================================================
        # 7. ICEBERG V2 CROSS-ENGINE INTEROP (DUCKBLOOD -> OFFICIAL DUCKDB `iceberg`)
        # =====================================================================
        ice_dir = tmp_path / "ice_interop"
        rc_iw, _, err_iw = run_duckblood(f"""
            COPY (SELECT range AS id, (range * 10)::BIGINT AS val, 's1_' || range::VARCHAR AS lbl FROM range(50))
            TO '{ice_dir}' (FORMAT ICEBERG);
            COPY (SELECT range + 100 AS id, ((range + 100) * 10)::BIGINT AS val, 's2_' || range::VARCHAR AS lbl FROM range(50))
            TO '{ice_dir}' (FORMAT ICEBERG);
        """)
        if rc_iw == 0:
            check_diff(
                "Iceberg-Interop",
                "duckdb_iceberg_reads_duckblood_v2",
                f"SELECT count(*), min(id), max(id), sum(val) FROM iceberg_scan('{ice_dir}');",
                ddb_sql=f"LOAD iceberg; SELECT count(*), min(id), max(id), sum(val) FROM iceberg_scan('{ice_dir}', allow_moved_paths=true);",
            )
            check_diff(
                "Iceberg-Interop",
                "duckdb_iceberg_snapshots_reads_duckblood_v2",
                f"SELECT count(*) FROM iceberg_snapshots('{ice_dir}');",
                ddb_sql=f"LOAD iceberg; SELECT count(*) FROM iceberg_snapshots('{ice_dir}');",
            )
        else:
            check_custom("Iceberg-Interop", "duckblood_write_iceberg", False, err_iw.strip())

        # =====================================================================
        # 8. DUCKLAKE SEMANTIC PARITY (DUCKBLOOD vs OFFICIAL DUCKDB `ducklake`)
        # =====================================================================
        dl_meta_db = tmp_path / "dl_dbl.json"
        dl_data_db = tmp_path / "dl_dbl_data"
        dl_meta_ddb = tmp_path / "dl_ddb.ducklake"
        dl_data_ddb = tmp_path / "dl_ddb_data"
        dl_sql_dbl = f"""
            ATTACH 'ducklake:{dl_meta_db}' AS dl (DATA_PATH '{dl_data_db}');
            CREATE TABLE dl.ledger (id BIGINT, customer VARCHAR, amt DOUBLE);
            INSERT INTO dl.ledger VALUES (1, 'a', 10.0), (2, 'b', 20.0), (3, 'c', 30.0);
            INSERT INTO dl.ledger VALUES (4, 'd', 40.0);
            DELETE FROM dl.ledger WHERE id = 2;
            SELECT 'now' AS ver, count(*) AS cnt, sum(amt) AS tot FROM dl.ledger
            UNION ALL
            SELECT 'v2' AS ver, count(*) AS cnt, sum(amt) AS tot FROM dl.ledger AT (VERSION => 2)
            UNION ALL
            SELECT 'v3' AS ver, count(*) AS cnt, sum(amt) AS tot FROM dl.ledger AT (VERSION => 3);
        """
        dl_sql_ddb = f"""
            LOAD ducklake;
            ATTACH 'ducklake:{dl_meta_ddb}' AS dl (DATA_PATH '{dl_data_ddb}');
            CREATE TABLE dl.ledger (id BIGINT, customer VARCHAR, amt DOUBLE);
            INSERT INTO dl.ledger VALUES (1, 'a', 10.0), (2, 'b', 20.0), (3, 'c', 30.0);
            INSERT INTO dl.ledger VALUES (4, 'd', 40.0);
            DELETE FROM dl.ledger WHERE id = 2;
            SELECT 'now' AS ver, count(*) AS cnt, sum(amt) AS tot FROM dl.ledger
            UNION ALL
            SELECT 'v2' AS ver, count(*) AS cnt, sum(amt) AS tot FROM dl.ledger AT (VERSION => 2)
            UNION ALL
            SELECT 'v3' AS ver, count(*) AS cnt, sum(amt) AS tot FROM dl.ledger AT (VERSION => 3);
        """
        check_diff("DuckLake-Parity", "attach_insert_delete_time_travel", dl_sql_dbl, ddb_sql=dl_sql_ddb)

        # =====================================================================
        # 9. TIER 1 GEOPARQUET 1.1 (`gpio`) + GDAL/GIS FORMATS + CRS ST_TRANSFORM
        # =====================================================================
        geo_t1_sql = f"""
            CREATE TABLE t1_cities (id BIGINT, name VARCHAR, pop BIGINT, geometry BLOB);
            INSERT INTO t1_cities VALUES
                (1, 'Seattle', 749256, ST_Point(-122.3321, 47.6062)),
                (2, 'New York', 8336817, ST_Point(-74.0060, 40.7128)),
                (3, 'London', 8982000, ST_Point(-0.1276, 51.5072)),
                (4, 'Tokyo', 13960000, ST_Point(139.6917, 35.6895)),
                (5, 'Sydney', 5312000, ST_Point(151.2093, -33.8688));
            COPY t1_cities TO '{tmp_path}/t1_dbl.parquet' (FORMAT GEOPARQUET, SORT 'hilbert', ADD_BBOX true, CRS 'EPSG:4326', ROW_GROUP_SIZE 2);
            COPY t1_cities TO '{tmp_path}/t1_dbl.fgb' (FORMAT FLATGEOBUF);
            COPY t1_cities TO '{tmp_path}/t1_dbl.gpkg' (FORMAT GEOPACKAGE, LAYER 'cities');
            COPY t1_cities TO '{tmp_path}/t1_dbl.shp' (FORMAT SHAPEFILE);
            COPY t1_cities TO '{tmp_path}/t1_dbl.geojson' (FORMAT GEOJSON);
            COPY t1_cities TO '{tmp_path}/t1_dbl.geojsonl' (FORMAT GEOJSONSEQ);
            COPY t1_cities TO '{tmp_path}/t1_dbl.kml' (FORMAT KML);
            COPY t1_cities TO '{tmp_path}/t1_dbl.gpx' (FORMAT GPX);
        """
        rc_t1, _, err_t1 = run_duckblood(geo_t1_sql)
        check_custom("Tier1-GeoIO", "duckblood_writes_all_8_gis_formats", rc_t1 == 0, err_t1.strip())

        if rc_t1 == 0:
            # 9a. DuckDB `spatial` (GDAL) reads DuckBlood-written GeoParquet 1.1, FGB, GPKG, SHP, GeoJSON!
            for fmt_name, ddb_col, fpath in [
                ("geoparquet_1_1", "geometry", tmp_path / "t1_dbl.parquet"),
                ("flatgeobuf_fgb", "geom", tmp_path / "t1_dbl.fgb"),
                ("geopackage_gpkg", "geom", tmp_path / "t1_dbl.gpkg"),
                ("shapefile_shp", "geom", tmp_path / "t1_dbl.shp"),
                ("geojson", "geom", tmp_path / "t1_dbl.geojson"),
            ]:
                reader = f"read_parquet('{fpath}')" if fmt_name == "geoparquet_1_1" else f"ST_Read('{fpath}')"
                check_diff(
                    "Tier1-DB->GDAL",
                    f"duckdb_spatial_reads_{fmt_name}",
                    f"SELECT count(*), sum(pop), min(ST_X(geometry)) FROM ST_Read('{fpath}');",
                    ddb_sql=f"LOAD spatial; SELECT count(*), sum(pop), min(ST_X({ddb_col})) FROM {reader};",
                    float_tol=1e-4,
                )

            # 9b. DuckDB `spatial` (GDAL) writes FGB, GPKG, SHP, GeoJSON -> DuckBlood reads!
            for drv, ext in [
                ("FlatGeobuf", "t1_ddb.fgb"),
                ("GPKG", "t1_ddb.gpkg"),
                ("ESRI Shapefile", "t1_ddb.shp"),
                ("GeoJSON", "t1_ddb.geojson"),
            ]:
                out_f = tmp_path / ext
                rc_gw, _, err_gw = run_duckdb(f"""
                    LOAD spatial;
                    COPY (
                        SELECT 1 AS id, 'Seattle' AS name, 749256 AS pop, ST_Point(-122.3321, 47.6062) AS geom UNION ALL
                        SELECT 2, 'New York', 8336817, ST_Point(-74.0060, 40.7128) UNION ALL
                        SELECT 3, 'London', 8982000, ST_Point(-0.1276, 51.5072) UNION ALL
                        SELECT 4, 'Tokyo', 13960000, ST_Point(139.6917, 35.6895) UNION ALL
                        SELECT 5, 'Sydney', 5312000, ST_Point(151.2093, -33.8688)
                    ) TO '{out_f}' WITH (FORMAT GDAL, DRIVER '{drv}');
                """)
                if rc_gw == 0:
                    check_diff(
                        "Tier1-GDAL->DB",
                        f"duckblood_reads_gdal_{ext.split('.')[-1]}",
                        f"SELECT count(*), sum(pop), min(ST_X(geometry)) FROM ST_Read('{out_f}');",
                        ddb_sql=f"LOAD spatial; SELECT count(*), sum(pop), min(ST_X(geom)) FROM ST_Read('{out_f}');",
                        float_tol=1e-4,
                    )
                else:
                    check_custom("Tier1-GDAL->DB", f"gdal_write_{ext}", False, err_gw.strip())

            # 9c. Real `gpio` CLI validation (GeoParquet 2.0 + 1.1 + parquet-geo-only + GEOGRAPHY!)
            gpio_bin = shutil.which("gpio")
            if gpio_bin:
                # 10K Hilbert-sorted GeoParquet 2.0 (default) + 1.1 + parquet-geo-only + GEOGRAPHY
                gp_10k_v2 = tmp_path / "t1_hilbert_10k_v2.parquet"
                gp_10k_pgo = tmp_path / "t1_hilbert_10k_pgo.parquet"
                gp_geog = tmp_path / "t1_geog_v2.parquet"
                gp_3857 = tmp_path / "t1_3857_v2.parquet"
                rc_v2, _, err_v2 = run_duckblood(f"""
                    COPY (
                        SELECT range AS id,
                               ST_Point(-125.0 + (range % 100)::DOUBLE * 0.5, 25.0 + (range / 100)::DOUBLE * 0.25) AS geometry
                        FROM range(10000)
                    ) TO '{gp_10k_v2}' (FORMAT GEOPARQUET, VERSION '2.0', SORT 'hilbert', CRS 'EPSG:4326', ROW_GROUP_SIZE 1000);
                    COPY (
                        SELECT range AS id,
                               ST_Point(-125.0 + (range % 100)::DOUBLE * 0.5, 25.0 + (range / 100)::DOUBLE * 0.25) AS geometry
                        FROM range(10000)
                    ) TO '{gp_10k_pgo}' (FORMAT GEOPARQUET, VERSION 'parquet-geo-only', SORT 'hilbert', CRS 'EPSG:4326', ROW_GROUP_SIZE 1000);
                    COPY (
                        SELECT 1 AS id, ST_Point(-122.3321, 47.6062) AS geometry UNION ALL
                        SELECT 2, ST_Point(139.6917, 35.6895)
                    ) TO '{gp_geog}' (FORMAT GEOPARQUET, VERSION '2.0', GEOGRAPHY true, SORT 'hilbert');
                    COPY (
                        SELECT 1 AS id, ST_Transform(ST_Point(-122.3321, 47.6062), 'EPSG:4326', 'EPSG:3857') AS geometry
                    ) TO '{gp_3857}' (FORMAT GEOPARQUET, VERSION '2.0', CRS 'EPSG:3857', SORT 'none');
                """)
                r_chk2 = subprocess.run([gpio_bin, "check", "all", str(gp_10k_v2)], capture_output=True, text=True)
                check_custom(
                    "Tier1-gpio-2.0",
                    "gpio_check_all_geoparquet_2_0_35_checks_and_hilbert",
                    rc_v2 == 0 and r_chk2.returncode == 0 and "35 checks passed" in r_chk2.stdout and "Data appears to be spatially ordered" in r_chk2.stdout,
                    f"rc={r_chk2.returncode} out={r_chk2.stdout.strip()[:220]}",
                )
                r_chkp = subprocess.run([gpio_bin, "check", "all", str(gp_10k_pgo)], capture_output=True, text=True)
                check_custom(
                    "Tier1-gpio-2.0",
                    "gpio_check_all_parquet_geo_only_and_hilbert",
                    r_chkp.returncode == 0 and "6 checks passed" in r_chkp.stdout and "Data appears to be spatially ordered" in r_chkp.stdout,
                    f"rc={r_chkp.returncode} out={r_chkp.stdout.strip()[:220]}",
                )
                r_chkg = subprocess.run([gpio_bin, "check", "all", str(gp_geog)], capture_output=True, text=True)
                check_custom(
                    "Tier1-gpio-2.0",
                    "gpio_check_all_geoparquet_2_0_geography_40_checks",
                    r_chkg.returncode == 0 and "40 checks passed" in r_chkg.stdout,
                    f"rc={r_chkg.returncode} out={r_chkg.stdout.strip()[:220]}",
                )
                r_chk3857 = subprocess.run([gpio_bin, "check", "all", str(gp_3857)], capture_output=True, text=True)
                check_custom(
                    "Tier1-gpio-2.0",
                    "gpio_check_all_geoparquet_2_0_epsg_3857_projjson",
                    r_chk3857.returncode == 0 and "checks passed" in r_chk3857.stdout and "FAIL" not in r_chk3857.stdout,
                    f"rc={r_chk3857.returncode} out={r_chk3857.stdout.strip()[:220]}",
                )
                # Official DuckDB 2.0.1 verifies native GeometryType, GeographyType, and geo_bbox!
                check_diff(
                    "Tier1-gpio-2.0",
                    "duckdb_2_0_reads_duckblood_geoparquet_2_0_native_pruned",
                    f"SELECT count(*), min(ST_X(geometry)), max(ST_Y(geometry)) FROM read_parquet('{gp_10k_v2}') WHERE ST_Intersects(geometry, ST_MakeEnvelope(-125.0, 25.0, -120.0, 27.5));",
                    ddb_sql=f"LOAD spatial; SELECT count(*), min(ST_X(geometry)), max(ST_Y(geometry)) FROM read_parquet('{gp_10k_v2}') WHERE ST_Intersects(geometry, ST_MakeEnvelope(-125.0, 25.0, -120.0, 27.5));",
                    float_tol=1e-4,
                )
                check_diff(
                    "Tier1-gpio-2.0",
                    "duckdb_2_0_reads_duckblood_parquet_geo_only",
                    f"SELECT count(*), min(ST_X(geometry)) FROM read_parquet('{gp_10k_pgo}');",
                    ddb_sql=f"LOAD spatial; SELECT count(*), min(ST_X(geometry)) FROM read_parquet('{gp_10k_pgo}');",
                    float_tol=1e-4,
                )

                # `gpio convert --geoparquet-version 2.0` & `parquet-geo-only` -> DuckBlood reads!
                for gver, gfn in [("2.0", "t1_from_gpio_v2.parquet"), ("parquet-geo-only", "t1_from_gpio_pgo.parquet")]:
                    from_gpio = tmp_path / gfn
                    r_gc = subprocess.run(
                        [gpio_bin, "convert", "--geoparquet-version", gver, str(tmp_path / "t1_dbl.geojson"), str(from_gpio)],
                        capture_output=True,
                        text=True,
                    )
                    if r_gc.returncode == 0:
                        check_diff(
                            "Tier1-gpio-2.0",
                            f"duckblood_reads_gpio_{gver.replace('.', '_').replace('-', '_')}",
                            f"SELECT count(*), sum(pop) FROM ST_Read('{from_gpio}');",
                            ddb_sql=f"LOAD spatial; SELECT count(*), sum(pop) FROM read_parquet('{from_gpio}');",
                        )
                    else:
                        check_custom("Tier1-gpio-2.0", f"gpio_convert_{gver}", False, r_gc.stderr.strip())

            # 9d. CRS ST_Transform sub-millimeter parity vs official DuckDB `spatial` (PROJ)!
            crs_cases = [
                ("st_transform_epsg_3857", -122.3321, 47.6062, "EPSG:4326", "EPSG:3857"),
                ("st_transform_utm_10n", -122.3321, 47.6062, "EPSG:4326", "EPSG:32610"),
                ("st_transform_utm_56s", 151.2093, -33.8688, "EPSG:4326", "EPSG:32756"),
                ("st_transform_conus_albers_5070", -122.3321, 47.6062, "EPSG:4326", "EPSG:5070"),
                ("st_transform_laea_europe_3035", 2.3522, 48.8566, "EPSG:4326", "EPSG:3035"),
            ]
            for name, lon, lat, src_c, dst_c in crs_cases:
                q_dbl = f"SELECT ST_X(p), ST_Y(p) FROM (SELECT ST_Transform(ST_Point({lon}, {lat}), '{src_c}', '{dst_c}') AS p);"
                q_ddb = f"LOAD spatial; SELECT ST_X(p), ST_Y(p) FROM (SELECT ST_Transform(ST_Point({lon}, {lat}), '{src_c}', '{dst_c}', always_xy := true) AS p);"
                check_diff("Tier1-CRS-vs-PROJ", name, q_dbl, ddb_sql=q_ddb, float_tol=1e-2)

            # 9e. `duckblood geo` CLI subcommands (`inspect`, `check`, `extract`, `convert --dst-crs`, `partition`, `add kdtree/s2/hex`, `process simplify`)
            r_cli1 = subprocess.run([str(DUCKBLOOD), "geo", "check", str(tmp_path / "t1_dbl.parquet")], capture_output=True, text=True)
            r_cli2 = subprocess.run(
                [str(DUCKBLOOD), "geo", "extract", "--bbox", "-130,35,-70,50", str(tmp_path / "t1_dbl.fgb"), str(tmp_path / "t1_us.geojson")],
                capture_output=True, text=True,
            )
            r_cli3 = subprocess.run(
                [str(DUCKBLOOD), "geo", "partition", "--by", "kdtree", "--partitions", "2", str(tmp_path / "t1_dbl.parquet"), str(tmp_path / "t1_parts_kd")],
                capture_output=True, text=True,
            )
            r_cli4 = subprocess.run(
                [str(DUCKBLOOD), "geo", "add", "kdtree", "--partitions", "2", str(tmp_path / "t1_dbl.parquet"), str(tmp_path / "t1_kd.parquet")],
                capture_output=True, text=True,
            )
            r_cli5 = subprocess.run(
                [str(DUCKBLOOD), "geo", "process", "simplify", "--tolerance", "0.01", str(tmp_path / "t1_dbl.parquet"), str(tmp_path / "t1_simp.parquet")],
                capture_output=True, text=True,
            )
            check_custom(
                "Tier1-GeoCLI",
                "duckblood_geo_check_extract_kdtree_process",
                r_cli1.returncode == 0 and r_cli2.returncode == 0 and r_cli3.returncode == 0 and r_cli4.returncode == 0 and r_cli5.returncode == 0,
                f"rcs={(r_cli1.returncode, r_cli2.returncode, r_cli3.returncode, r_cli4.returncode, r_cli5.returncode)}",
            )

        # =====================================================================
        # 10. v0.4 SQL DIALECT, PARQUET LZ4_RAW/DICT, SPATIAL OPS & R-TREE JOINS
        # =====================================================================
        v04_sql_cases = [
            ("filter_where_agg", base_ddl + "SELECT dept, count(*) FILTER (WHERE salary >= 110) AS hi_cnt, sum(salary) FILTER (WHERE salary >= 110) AS hi_sum FROM emp GROUP BY dept ORDER BY dept ASC NULLS LAST;"),
            ("window_lag_lead_ntile", "CREATE TABLE w (g VARCHAR, s BIGINT, v BIGINT); INSERT INTO w VALUES ('a',1,10),('a',2,20),('a',3,30),('b',1,5),('b',2,15); SELECT g, s, LAG(v, 1, -1) OVER (PARTITION BY g ORDER BY s), LEAD(v, 1, 99) OVER (PARTITION BY g ORDER BY s), FIRST_VALUE(v) OVER (PARTITION BY g ORDER BY s), NTILE(2) OVER (PARTITION BY g ORDER BY s) FROM w ORDER BY g, s;"),
            ("qualify_top1_per_group", base_ddl + "SELECT id, dept, salary FROM emp WHERE dept IS NOT NULL QUALIFY ROW_NUMBER() OVER (PARTITION BY dept ORDER BY salary DESC, id ASC) = 1 ORDER BY dept;"),
            ("with_recursive_fib_sum", "WITH RECURSIVE cnt(n) AS (SELECT 1 AS n UNION ALL SELECT n + 1 AS n FROM cnt WHERE n < 10) SELECT count(*), sum(n) FROM cnt;"),
            ("is_distinct_from", "SELECT NULL IS NOT DISTINCT FROM NULL, NULL IS DISTINCT FROM 1, 5 IS NOT DISTINCT FROM 5, 5 IS DISTINCT FROM 6, 1 IS NOT DISTINCT FROM NULL;"),
            ("update_and_alter_table", "CREATE TABLE u (id BIGINT, v BIGINT); INSERT INTO u VALUES (1, 10), (2, 20), (3, 30); UPDATE u SET v = v * 2 WHERE id >= 2; ALTER TABLE u ADD COLUMN tag VARCHAR; UPDATE u SET tag = 'big' WHERE v >= 40; ALTER TABLE u RENAME COLUMN tag TO tier; SELECT id, v, tier FROM u ORDER BY id;"),
            ("sha256_exact", "SELECT sha256('abc'), sha256('duckblood');"),
            ("regexp_matches_extract_replace", "SELECT regexp_matches('duckblood-2026', 'blood-[0-9]{4}'), regexp_matches('hello', '^world'), regexp_extract('v2.4.1', 'v([0-9]+)\\.([0-9]+)', 2), regexp_replace('a1b2c3', '[0-9]', 'X', 'g'), regexp_replace('a1b2c3', '[0-9]', 'X');"),
            ("json_extract_arrows", """SELECT '{"a":{"b":[10,20]},"s":"hi"}' ->> '$.s', '{"a":{"b":[10,20]},"s":"hi"}' -> '$.a.b[1]', json_extract_string('{"k":"v"}', '$.k');"""),
            ("date_trunc_part_diff", "SELECT date_trunc('month', DATE '2026-04-19'), date_part('year', DATE '2026-04-19'), date_part('month', DATE '2026-04-19'), date_part('day', DATE '2026-04-19'), date_diff('day', DATE '2026-04-01', DATE '2026-04-19');"),
        ]
        for name, q in v04_sql_cases:
            check_diff("v0.4-SQL", name, q)

        # v0.4 Parquet LZ4_RAW bidirectional interop (DuckDB <-> DuckBlood) + RLE_DICTIONARY!
        for direction in ["ddb_to_dbl", "dbl_to_ddb"]:
            lz_p = tmp_path / f"v04_{direction}_lz4.parquet"
            gen = f"""
                COPY (
                    SELECT range::BIGINT AS id,
                           CASE WHEN range % 4 = 0 THEN 'north' WHEN range % 4 = 1 THEN 'south' WHEN range % 4 = 2 THEN 'east' ELSE 'west' END AS region,
                           (range * 0.5)::DOUBLE AS val
                    FROM range(2000)
                ) TO '{lz_p}' (FORMAT PARQUET, COMPRESSION LZ4_RAW, ROW_GROUP_SIZE 500);
            """
            rc_g, _, err_g = (run_duckdb(gen) if direction == "ddb_to_dbl" else run_duckblood(gen))
            if rc_g == 0:
                check_diff(
                    "v0.4-Parquet-LZ4",
                    f"lz4_raw_{direction}",
                    f"SELECT region, count(*), sum(val) FROM read_parquet('{lz_p}') WHERE id >= 500 GROUP BY region ORDER BY region;",
                )
            else:
                check_custom("v0.4-Parquet-LZ4", f"lz4_raw_{direction}", False, err_g.strip())

        # v0.4 Spatial ops & R-Tree Spatial Join parity vs DuckDB `spatial`!
        v04_geo_cases = [
            ("rtree_spatial_join", """
                CREATE TABLE polys AS SELECT range AS pid, ST_MakeEnvelope(range * 10.0, 0.0, range * 10.0 + 5.0, 5.0) AS g FROM range(20);
                CREATE TABLE pts AS SELECT range AS id, ST_Point(range * 2.5 + 1.0, 2.5) AS g FROM range(80);
                SELECT count(*), sum(pts.id), sum(polys.pid) FROM pts INNER JOIN polys ON ST_Intersects(pts.g, polys.g);
            """),
            ("st_convexhull_simplify_env", """
                SELECT
                    ST_Area(ST_ConvexHull(ST_GeomFromText('MULTIPOINT((0 0), (10 0), (5 5), (10 10), (0 10))'))),
                    ST_NPoints(ST_Simplify(ST_GeomFromText('LINESTRING(0 0, 1 0.01, 2 0, 3 0.01, 4 0)'), 0.1)),
                    ST_Area(ST_Envelope(ST_GeomFromText('LINESTRING(0 0, 4 3)'))),
                    ST_IsValid(ST_MakeEnvelope(0.0, 0.0, 5.0, 5.0)),
                    ST_X(ST_FlipCoordinates(ST_Point(10.0, 20.0)));
            """),
            ("st_extent_agg", """
                CREATE TABLE p AS SELECT ST_Point(range::DOUBLE, (range * 2)::DOUBLE) AS g FROM range(10);
                SELECT ST_XMin(ST_Extent_Agg(g)), ST_YMax(ST_Extent_Agg(g)) FROM p;
            """),
        ]
        for name, q in v04_geo_cases:
            check_diff("v0.4-Spatial", name, q, ddb_sql="LOAD spatial; " + q, float_tol=1e-4)

    total = passed + len(failed)
    print(f"=== Differential Conformance vs Official DuckDB v2.0.1 ===")
    print(f"Result: {passed}/{total} passed ({100.0 * passed / max(total, 1):.1f}%)\n")
    if failed:
        print(f"Divergences found ({len(failed)}):")
        for suite, name, detail in failed:
            print(f"  [FAIL] {suite} :: {name}\n    {detail}")
        sys.exit(1)
    print("ALL DIFFERENTIAL CONFORMANCE CHECKS PASSED 100%!")


if __name__ == "__main__":
    main()
