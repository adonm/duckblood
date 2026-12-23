package duckblood

import (
	"bufio"
	"bytes"
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"fmt"
	"net/url"
	"os"
	"strings"
	"testing"
	"time"
)

func TestParseDSN(t *testing.T) {
	cfg, err := ParseDSN(":memory:?threads=4&bin=/usr/local/bin/duckblood&cache_mb=256&range_chunk_kb=64&disk_cache_dir=/tmp/dc&disk_cache_mb=512&s3_endpoint=http://127.0.0.1:8014&aws_region=us-west-2")
	if err != nil {
		t.Fatalf("ParseDSN failed: %v", err)
	}
	if cfg.Path != ":memory:" {
		t.Fatalf("unexpected path: %q", cfg.Path)
	}
	if cfg.Threads != 4 || cfg.Bin != "/usr/local/bin/duckblood" || cfg.CacheMB != 256 || cfg.RangeChunkKB != 64 {
		t.Fatalf("unexpected cfg: %+v", cfg)
	}
	if cfg.DiskCacheDir != "/tmp/dc" || cfg.DiskCacheMB != 512 || cfg.S3Endpoint != "http://127.0.0.1:8014" || cfg.AWSRegion != "us-west-2" {
		t.Fatalf("unexpected extended cfg: %+v", cfg)
	}

	def, err := ParseDSN("")
	if err != nil || def.Path != ":memory:" {
		t.Fatalf("unexpected default DSN: %+v, err=%v", def, err)
	}

	if _, err := ParseDSN(":memory:?threads=0"); err == nil {
		t.Fatalf("expected error on threads=0")
	}
	if _, err := ParseDSN(":memory:?cache_mb=abc"); err == nil {
		t.Fatalf("expected error on cache_mb=abc")
	}
}

// TestHelperMockIPCProcess acts as an in-process fake `duckblood --serve-ipc` binary when
// invoked by the unit tests below via os.Args[0], enabling deterministic testing of the full
// database/sql driver, typed Rows decoding, context cancellation, and Appender batching.
func TestHelperMockIPCProcess(t *testing.T) {
	if os.Getenv("DUCKBLOOD_MOCK_IPC") != "1" {
		return
	}
	tables := map[string][][]any{}
	reader := bufio.NewReader(os.Stdin)
	writer := bufio.NewWriter(os.Stdout)

	writeResp := func(resp ipcResponse) {
		b, _ := json.Marshal(resp)
		_, _ = writer.Write(b)
		_ = writer.WriteByte('\n')
		_ = writer.Flush()
	}

	for {
		line, err := reader.ReadBytes('\n')
		if len(line) > 0 {
			var req ipcRequest
			dec := json.NewDecoder(bytes.NewReader(line))
			dec.UseNumber()
			if uerr := dec.Decode(&req); uerr != nil {
				writeResp(ipcResponse{OK: false, Error: "bad json"})
				continue
			}
			switch req.Op {
			case "ping":
				writeResp(ipcResponse{OK: true})
			case "close":
				writeResp(ipcResponse{OK: true})
				os.Exit(0)
			case "append":
				tables[req.Table] = append(tables[req.Table], req.Rows...)
				writeResp(ipcResponse{OK: true, Appended: int64(len(req.Rows))})
			case "exec":
				q := strings.TrimSpace(req.SQL)
				switch {
				case strings.HasPrefix(q, "SET "):
					writeResp(ipcResponse{OK: true})
				case q == "SLEEP":
					time.Sleep(5 * time.Second)
					writeResp(ipcResponse{OK: true})
				case strings.HasPrefix(q, "COUNT_TABLE "):
					tbl := strings.TrimSpace(strings.TrimPrefix(q, "COUNT_TABLE "))
					writeResp(ipcResponse{
						OK:      true,
						Columns: []ipcColumn{{Name: "cnt", Type: "BIGINT"}},
						Rows:    [][]any{{len(tables[tbl])}},
					})
				case strings.HasPrefix(q, "ECHO_TYPES"):
					writeResp(ipcResponse{
						OK: true,
						Columns: []ipcColumn{
							{Name: "id", Type: "BIGINT"},
							{Name: "score", Type: "DOUBLE"},
							{Name: "active", Type: "BOOLEAN"},
							{Name: "name", Type: "VARCHAR"},
							{Name: "opt", Type: "VARCHAR"},
						},
						Rows: [][]any{
							{int64(9007199254740995), 3.14159, true, "alice", nil},
							{int64(2), -1.5, false, fmt.Sprint(req.Params), "ok"},
						},
					})
				default:
					writeResp(ipcResponse{
						OK:      true,
						Columns: []ipcColumn{{Name: "Count", Type: "VARCHAR"}},
						Rows:    [][]any{{"1"}},
					})
				}
			default:
				writeResp(ipcResponse{OK: false, Error: "unknown op"})
			}
		}
		if err != nil {
			os.Exit(0)
		}
	}
}

func mockIPCDSN(t *testing.T) string {
	t.Helper()
	t.Setenv("DUCKBLOOD_MOCK_IPC", "1")
	exe, err := os.Executable()
	if err != nil {
		t.Fatalf("os.Executable: %v", err)
	}
	q := url.Values{}
	q.Set("bin", exe)
	q.Set("threads", "2")
	q.Add("arg", "-test.run=^TestHelperMockIPCProcess$")
	q.Add("arg", "--")
	return ":memory:?" + q.Encode()
}

func TestDriverQueryCancelAndAppender(t *testing.T) {
	db, err := sql.Open("duckblood", mockIPCDSN(t))
	if err != nil {
		t.Fatalf("sql.Open: %v", err)
	}
	defer db.Close()
	db.SetMaxOpenConns(1)

	ctx := context.Background()
	if err := db.PingContext(ctx); err != nil {
		t.Fatalf("PingContext: %v", err)
	}

	// 1. Query with typed values including 64-bit integer > 2^53 and NULL.
	rows, err := db.QueryContext(ctx, "ECHO_TYPES WHERE x = ? AND y = $2", 42, "hi")
	if err != nil {
		t.Fatalf("QueryContext: %v", err)
	}
	defer rows.Close()

	if !rows.Next() {
		t.Fatalf("expected row 1")
	}
	var (
		id     int64
		score  float64
		active bool
		name   string
		opt    sql.NullString
	)
	if err := rows.Scan(&id, &score, &active, &name, &opt); err != nil {
		t.Fatalf("Scan row 1: %v", err)
	}
	if id != 9007199254740995 || score != 3.14159 || !active || name != "alice" || opt.Valid {
		t.Fatalf("unexpected row 1: id=%d score=%v active=%v name=%q opt=%+v", id, score, active, name, opt)
	}
	if !rows.Next() {
		t.Fatalf("expected row 2")
	}
	if err := rows.Scan(&id, &score, &active, &name, &opt); err != nil {
		t.Fatalf("Scan row 2: %v", err)
	}
	if id != 2 || score != -1.5 || active || !opt.Valid || opt.String != "ok" {
		t.Fatalf("unexpected row 2: id=%d score=%v active=%v name=%q opt=%+v", id, score, active, name, opt)
	}
	if rows.Next() {
		t.Fatalf("unexpected extra row")
	}
	_ = rows.Close()

	// 2. Appender batching (auto-flush at 2048 rows + manual Flush + Close).
	conn, err := db.Conn(ctx)
	if err != nil {
		t.Fatalf("db.Conn: %v", err)
	}
	app, err := NewAppenderFromConn(conn, "main", "events")
	if err != nil {
		t.Fatalf("NewAppenderFromConn: %v", err)
	}
	for i := 0; i < DefaultAppenderBatchSize+5; i++ {
		if err := app.AppendRow(i, fmt.Sprintf("evt-%d", i), float64(i)*0.5); err != nil {
			t.Fatalf("AppendRow %d: %v", i, err)
		}
	}
	if err := app.Close(); err != nil {
		t.Fatalf("Appender.Close: %v", err)
	}

	var cnt int64
	if err := conn.QueryRowContext(ctx, "COUNT_TABLE events").Scan(&cnt); err != nil {
		t.Fatalf("COUNT_TABLE events: %v", err)
	}
	if cnt != DefaultAppenderBatchSize+5 {
		t.Fatalf("expected %d appended rows, got %d", DefaultAppenderBatchSize+5, cnt)
	}

	// 3. CloseWithCancel discards buffered rows without flushing!
	cancelApp, err := NewAppenderFromConn(conn, "", "events")
	if err != nil {
		t.Fatalf("NewAppenderFromConn cancel: %v", err)
	}
	for i := 0; i < 10; i++ {
		if err := cancelApp.AppendRow(i, "discarded", 0.0); err != nil {
			t.Fatalf("AppendRow discard: %v", err)
		}
	}
	if err := cancelApp.CloseWithCancel(); err != nil {
		t.Fatalf("CloseWithCancel: %v", err)
	}
	if err := conn.QueryRowContext(ctx, "COUNT_TABLE events").Scan(&cnt); err != nil {
		t.Fatalf("COUNT_TABLE after cancel: %v", err)
	}
	if cnt != DefaultAppenderBatchSize+5 {
		t.Fatalf("CloseWithCancel unexpectedly flushed rows: got %d", cnt)
	}
	_ = conn.Close()

	// 4. Context cancellation aborts an in-flight query promptly without hanging.
	cancelCtx, cancel := context.WithTimeout(context.Background(), 100*time.Millisecond)
	defer cancel()
	start := time.Now()
	_, err = db.ExecContext(cancelCtx, "SLEEP")
	elapsed := time.Since(start)
	if !errors.Is(err, context.DeadlineExceeded) {
		t.Fatalf("expected DeadlineExceeded, got %v", err)
	}
	if elapsed > 2*time.Second {
		t.Fatalf("cancellation took too long: %v", elapsed)
	}
}

func TestLiveDuckBloodBinary(t *testing.T) {
	bin := strings.TrimSpace(os.Getenv("DUCKBLOOD_BIN"))
	if bin == "" {
		t.Skip("DUCKBLOOD_BIN not set; skipping live binary integration test")
	}
	db, err := sql.Open("duckblood", ":memory:?bin="+url.QueryEscape(bin))
	if err != nil {
		t.Fatalf("sql.Open: %v", err)
	}
	defer db.Close()

	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	if err := db.PingContext(ctx); err != nil {
		t.Skipf("DUCKBLOOD_BIN %q does not support --serve-ipc yet: %v", bin, err)
	}

	if _, err := db.ExecContext(ctx, "CREATE TABLE go_test (id BIGINT, name VARCHAR, val DOUBLE)"); err != nil {
		t.Fatalf("CREATE TABLE: %v", err)
	}
	app, err := NewAppender(db, "go_test")
	if err != nil {
		t.Fatalf("NewAppender: %v", err)
	}
	if err := app.AppendRow(1, "alpha", 1.5); err != nil {
		t.Fatalf("AppendRow: %v", err)
	}
	if err := app.AppendRow(2, "beta", 2.5); err != nil {
		t.Fatalf("AppendRow: %v", err)
	}
	if err := app.Close(); err != nil {
		t.Fatalf("Close: %v", err)
	}
	var sum float64
	if err := db.QueryRowContext(ctx, "SELECT sum(val) FROM go_test WHERE id >= ?", 1).Scan(&sum); err != nil {
		t.Fatalf("SELECT sum: %v", err)
	}
	if sum != 4.0 {
		t.Fatalf("expected sum=4.0, got %v", sum)
	}
}
