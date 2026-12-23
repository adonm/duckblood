package duckblood

import (
	"bufio"
	"bytes"
	"context"
	"database/sql"
	"database/sql/driver"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"math"
	"net/url"
	"os"
	"os/exec"
	"reflect"
	"sort"
	"strconv"
	"strings"
	"sync"
	"time"
)

func init() {
	sql.Register("duckblood", &Driver{})
}

// DSNConfig holds parsed DuckBlood connection parameters from a DSN such as
// `:memory:?threads=4&bin=/path/to/duckblood`.
type DSNConfig struct {
	Path         string
	Bin          string
	Threads      int
	CacheMB      int
	RangeChunkKB int
	DiskCacheDir string
	DiskCacheMB  int
	S3Endpoint   string
	AWSRegion    string
	ExtraArgs    []string
}

// ParseDSN parses a DuckBlood DSN into a DSNConfig.
func ParseDSN(dsn string) (DSNConfig, error) {
	cfg := DSNConfig{Path: ":memory:"}
	trimmed := strings.TrimSpace(dsn)
	if trimmed == "" {
		return cfg, nil
	}

	pathPart := trimmed
	queryPart := ""
	if idx := strings.IndexByte(trimmed, '?'); idx >= 0 {
		pathPart = trimmed[:idx]
		queryPart = trimmed[idx+1:]
	}
	if strings.HasPrefix(pathPart, "file:") {
		pathPart = strings.TrimPrefix(pathPart, "file:")
	}
	if pathPart != "" {
		cfg.Path = pathPart
	}

	if queryPart == "" {
		return cfg, nil
	}
	vals, err := url.ParseQuery(queryPart)
	if err != nil {
		return DSNConfig{}, fmt.Errorf("duckblood: invalid DSN query %q: %w", queryPart, err)
	}
	if v := vals.Get("bin"); v != "" {
		cfg.Bin = v
	}
	if v := vals.Get("threads"); v != "" {
		n, err := strconv.Atoi(v)
		if err != nil || n <= 0 {
			return DSNConfig{}, fmt.Errorf("duckblood: invalid threads value %q", v)
		}
		cfg.Threads = n
	}
	if v := vals.Get("cache_mb"); v != "" {
		n, err := strconv.Atoi(v)
		if err != nil || n <= 0 {
			return DSNConfig{}, fmt.Errorf("duckblood: invalid cache_mb value %q", v)
		}
		cfg.CacheMB = n
	}
	if v := vals.Get("range_chunk_kb"); v != "" {
		n, err := strconv.Atoi(v)
		if err != nil || n <= 0 {
			return DSNConfig{}, fmt.Errorf("duckblood: invalid range_chunk_kb value %q", v)
		}
		cfg.RangeChunkKB = n
	}
	if v := vals.Get("disk_cache_dir"); v != "" {
		cfg.DiskCacheDir = v
	}
	if v := vals.Get("disk_cache_mb"); v != "" {
		n, err := strconv.Atoi(v)
		if err != nil || n <= 0 {
			return DSNConfig{}, fmt.Errorf("duckblood: invalid disk_cache_mb value %q", v)
		}
		cfg.DiskCacheMB = n
	}
	if v := vals.Get("s3_endpoint"); v != "" {
		cfg.S3Endpoint = v
	}
	if v := vals.Get("aws_region"); v != "" {
		cfg.AWSRegion = v
	}
	if extra, ok := vals["arg"]; ok {
		cfg.ExtraArgs = append(cfg.ExtraArgs, extra...)
	}
	return cfg, nil
}

func resolveBinary(cfg DSNConfig) (string, error) {
	if cfg.Bin != "" {
		return cfg.Bin, nil
	}
	if env := strings.TrimSpace(os.Getenv("DUCKBLOOD_BIN")); env != "" {
		return env, nil
	}
	path, err := exec.LookPath("duckblood")
	if err != nil {
		return "", fmt.Errorf("duckblood: binary not found (set DSN ?bin=..., DUCKBLOOD_BIN, or PATH): %w", err)
	}
	return path, nil
}

// Driver implements database/sql/driver.Driver and driver.DriverContext.
type Driver struct{}

var (
	_ driver.Driver        = (*Driver)(nil)
	_ driver.DriverContext = (*Driver)(nil)
)

// Open opens a new DuckBlood connection for the given DSN.
func (d *Driver) Open(dsn string) (driver.Conn, error) {
	connector, err := d.OpenConnector(dsn)
	if err != nil {
		return nil, err
	}
	return connector.Connect(context.Background())
}

// OpenConnector returns a reusable Connector for the given DSN.
func (d *Driver) OpenConnector(dsn string) (driver.Connector, error) {
	cfg, err := ParseDSN(dsn)
	if err != nil {
		return nil, err
	}
	return &Connector{dsn: dsn, cfg: cfg}, nil
}

// Connector spawns persistent `duckblood --serve-ipc` subprocess connections.
type Connector struct {
	dsn string
	cfg DSNConfig
}

var _ driver.Connector = (*Connector)(nil)

// Driver returns the parent Driver.
func (c *Connector) Driver() driver.Driver { return &Driver{} }

// Connect launches a persistent `duckblood --serve-ipc` subprocess for one SQL connection.
func (c *Connector) Connect(ctx context.Context) (driver.Conn, error) {
	if err := ctx.Err(); err != nil {
		return nil, err
	}
	bin, err := resolveBinary(c.cfg)
	if err != nil {
		return nil, err
	}

	args := make([]string, 0, len(c.cfg.ExtraArgs)+14)
	args = append(args, c.cfg.ExtraArgs...)
	args = append(args, "--serve-ipc")
	if c.cfg.CacheMB > 0 {
		args = append(args, "--cache-mb", strconv.Itoa(c.cfg.CacheMB))
	}
	if c.cfg.RangeChunkKB > 0 {
		args = append(args, "--range-chunk-kb", strconv.Itoa(c.cfg.RangeChunkKB))
	}
	if c.cfg.DiskCacheDir != "" {
		args = append(args, "--disk-cache-dir", c.cfg.DiskCacheDir)
	}
	if c.cfg.DiskCacheMB > 0 {
		args = append(args, "--disk-cache-mb", strconv.Itoa(c.cfg.DiskCacheMB))
	}
	if c.cfg.S3Endpoint != "" {
		args = append(args, "--s3-endpoint", c.cfg.S3Endpoint)
	}
	if c.cfg.AWSRegion != "" {
		args = append(args, "--aws-region", c.cfg.AWSRegion)
	}

	cmd := exec.Command(bin, args...)
	stdin, err := cmd.StdinPipe()
	if err != nil {
		return nil, fmt.Errorf("duckblood: stdin pipe: %w", err)
	}
	stdout, err := cmd.StdoutPipe()
	if err != nil {
		_ = stdin.Close()
		return nil, fmt.Errorf("duckblood: stdout pipe: %w", err)
	}
	stderr := &boundedBuffer{limit: 16 * 1024}
	cmd.Stderr = stderr

	if err := cmd.Start(); err != nil {
		return nil, fmt.Errorf("duckblood: failed to start %q: %w", bin, err)
	}

	conn := &Conn{
		cmd:    cmd,
		stdin:  stdin,
		stdout: bufio.NewReaderSize(stdout, 64*1024),
		stderr: stderr,
		cfg:    c.cfg,
	}

	if err := conn.Ping(ctx); err != nil {
		_ = conn.Close()
		return nil, fmt.Errorf("duckblood: IPC handshake failed: %w", err)
	}

	if c.cfg.Threads > 0 {
		sqlSet := fmt.Sprintf("SET threads = %d", c.cfg.Threads)
		if _, err := conn.roundTrip(ctx, ipcRequest{Op: "exec", SQL: sqlSet}); err != nil {
			_ = conn.Close()
			return nil, fmt.Errorf("duckblood: set threads: %w", err)
		}
	}

	return conn, nil
}

type boundedBuffer struct {
	mu    sync.Mutex
	buf   bytes.Buffer
	limit int
}

func (b *boundedBuffer) Write(p []byte) (int, error) {
	b.mu.Lock()
	defer b.mu.Unlock()
	if b.buf.Len() < b.limit {
		rem := b.limit - b.buf.Len()
		if len(p) <= rem {
			_, _ = b.buf.Write(p)
		} else {
			_, _ = b.buf.Write(p[:rem])
		}
	}
	return len(p), nil
}

func (b *boundedBuffer) String() string {
	b.mu.Lock()
	defer b.mu.Unlock()
	return strings.TrimSpace(b.buf.String())
}

type ipcRequest struct {
	Op     string  `json:"op"`
	SQL    string  `json:"sql,omitempty"`
	Params []any   `json:"params,omitempty"`
	Table  string  `json:"table,omitempty"`
	Rows   [][]any `json:"rows,omitempty"`
}

type ipcColumn struct {
	Name string `json:"name"`
	Type string `json:"type"`
}

type ipcResponse struct {
	OK       bool        `json:"ok"`
	Error    string      `json:"error,omitempty"`
	Columns  []ipcColumn `json:"columns,omitempty"`
	Rows     [][]any     `json:"rows,omitempty"`
	Appended int64       `json:"appended,omitempty"`
}

// Conn represents a single persistent session backed by one `duckblood --serve-ipc` subprocess.
type Conn struct {
	mu     sync.Mutex
	cmd    *exec.Cmd
	stdin  io.WriteCloser
	stdout *bufio.Reader
	stderr *boundedBuffer
	cfg    DSNConfig
	closed bool
	bad    bool
	inTx   bool
}

var (
	_ driver.Conn               = (*Conn)(nil)
	_ driver.ConnBeginTx        = (*Conn)(nil)
	_ driver.ConnPrepareContext = (*Conn)(nil)
	_ driver.ExecerContext      = (*Conn)(nil)
	_ driver.QueryerContext     = (*Conn)(nil)
	_ driver.Pinger             = (*Conn)(nil)
	_ driver.Validator          = (*Conn)(nil)
)

// IsValid reports whether the subprocess connection is healthy.
func (c *Conn) IsValid() bool {
	c.mu.Lock()
	defer c.mu.Unlock()
	return !c.closed && !c.bad
}

// Ping verifies that the persistent IPC subprocess is alive and responsive.
func (c *Conn) Ping(ctx context.Context) error {
	_, err := c.roundTrip(ctx, ipcRequest{Op: "ping"})
	return err
}

// Prepare prepares a statement for execution on this connection.
func (c *Conn) Prepare(query string) (driver.Stmt, error) {
	return c.PrepareContext(context.Background(), query)
}

// PrepareContext prepares a statement with context validation.
func (c *Conn) PrepareContext(ctx context.Context, query string) (driver.Stmt, error) {
	if err := ctx.Err(); err != nil {
		return nil, err
	}
	if !c.IsValid() {
		return nil, driver.ErrBadConn
	}
	return &Stmt{conn: c, query: query}, nil
}

// Begin starts a client-side transaction handle.
func (c *Conn) Begin() (driver.Tx, error) {
	return c.BeginTx(context.Background(), driver.TxOptions{})
}

// BeginTx starts a client-side transaction handle.
func (c *Conn) BeginTx(ctx context.Context, _ driver.TxOptions) (driver.Tx, error) {
	if err := ctx.Err(); err != nil {
		return nil, err
	}
	c.mu.Lock()
	defer c.mu.Unlock()
	if c.closed || c.bad {
		return nil, driver.ErrBadConn
	}
	if c.inTx {
		return nil, errors.New("duckblood: nested transactions are not supported")
	}
	c.inTx = true
	return &Tx{conn: c}, nil
}

// ExecContext executes a SQL statement with optional positional (`?` / `$1`) parameters.
func (c *Conn) ExecContext(ctx context.Context, query string, args []driver.NamedValue) (driver.Result, error) {
	params, err := namedValuesToParams(args)
	if err != nil {
		return nil, err
	}
	resp, err := c.roundTrip(ctx, ipcRequest{
		Op:     "exec",
		SQL:    query,
		Params: params,
	})
	if err != nil {
		return nil, err
	}
	return execResultFromResponse(resp), nil
}

// QueryContext executes a SQL query and returns typed driver.Rows.
func (c *Conn) QueryContext(ctx context.Context, query string, args []driver.NamedValue) (driver.Rows, error) {
	params, err := namedValuesToParams(args)
	if err != nil {
		return nil, err
	}
	resp, err := c.roundTrip(ctx, ipcRequest{
		Op:     "exec",
		SQL:    query,
		Params: params,
	})
	if err != nil {
		return nil, err
	}
	return &Rows{
		columns: resp.Columns,
		rows:    resp.Rows,
	}, nil
}

// Close shuts down the persistent `duckblood --serve-ipc` subprocess cleanly.
func (c *Conn) Close() error {
	c.mu.Lock()
	if c.closed {
		c.mu.Unlock()
		return nil
	}
	c.closed = true
	bad := c.bad
	stdin := c.stdin
	cmd := c.cmd
	c.mu.Unlock()

	if !bad && stdin != nil {
		_, _ = stdin.Write([]byte("{\"op\":\"close\"}\n"))
	}
	if stdin != nil {
		_ = stdin.Close()
	}
	if cmd == nil || cmd.Process == nil {
		return nil
	}

	done := make(chan error, 1)
	go func() {
		done <- cmd.Wait()
	}()

	select {
	case <-done:
		return nil
	case <-time.After(2 * time.Second):
		_ = cmd.Process.Kill()
		<-done
		return nil
	}
}

func (c *Conn) killLocked() {
	c.bad = true
	c.closed = true
	if c.stdin != nil {
		_ = c.stdin.Close()
	}
	if c.cmd != nil && c.cmd.Process != nil {
		_ = c.cmd.Process.Kill()
	}
}

func (c *Conn) roundTrip(ctx context.Context, req ipcRequest) (*ipcResponse, error) {
	c.mu.Lock()
	defer c.mu.Unlock()

	if c.closed || c.bad {
		return nil, driver.ErrBadConn
	}
	if err := ctx.Err(); err != nil {
		return nil, err
	}

	payload, err := json.Marshal(req)
	if err != nil {
		return nil, fmt.Errorf("duckblood: marshal IPC request: %w", err)
	}
	payload = append(payload, '\n')

	type ioResult struct {
		line []byte
		err  error
	}
	done := make(chan ioResult, 1)
	go func() {
		if _, werr := c.stdin.Write(payload); werr != nil {
			done <- ioResult{err: werr}
			return
		}
		line, rerr := c.stdout.ReadBytes('\n')
		done <- ioResult{line: line, err: rerr}
	}()

	var res ioResult
	select {
	case res = <-done:
	case <-ctx.Done():
		// Terminate subprocess to abort in-flight query immediately and unblock reader goroutine.
		c.killLocked()
		<-done
		if c.cmd != nil {
			_ = c.cmd.Wait()
		}
		return nil, ctx.Err()
	}

	if res.err != nil {
		c.killLocked()
		if c.cmd != nil {
			_ = c.cmd.Wait()
		}
		stderrMsg := ""
		if c.stderr != nil {
			stderrMsg = c.stderr.String()
		}
		if stderrMsg != "" {
			return nil, fmt.Errorf("%w: ipc read failed: %v (stderr: %s)", driver.ErrBadConn, res.err, stderrMsg)
		}
		return nil, fmt.Errorf("%w: ipc read failed: %v", driver.ErrBadConn, res.err)
	}

	var resp ipcResponse
	dec := json.NewDecoder(bytes.NewReader(res.line))
	dec.UseNumber()
	if err := dec.Decode(&resp); err != nil {
		c.bad = true
		return nil, fmt.Errorf("duckblood: invalid IPC JSON response: %w", err)
	}
	if !resp.OK {
		msg := resp.Error
		if msg == "" {
			msg = "unknown error"
		}
		return nil, errors.New("duckblood: " + msg)
	}
	return &resp, nil
}

// Stmt implements database/sql/driver.Stmt and Stmt*Context.
type Stmt struct {
	conn   *Conn
	query  string
	closed bool
}

var (
	_ driver.Stmt             = (*Stmt)(nil)
	_ driver.StmtExecContext  = (*Stmt)(nil)
	_ driver.StmtQueryContext = (*Stmt)(nil)
)

func (s *Stmt) Close() error {
	s.closed = true
	return nil
}

// NumInput returns -1 so database/sql accepts arbitrary positional (`?` or `$N`) parameters.
func (s *Stmt) NumInput() int { return -1 }

func (s *Stmt) Exec(args []driver.Value) (driver.Result, error) {
	return s.ExecContext(context.Background(), valuesToNamed(args))
}

func (s *Stmt) Query(args []driver.Value) (driver.Rows, error) {
	return s.QueryContext(context.Background(), valuesToNamed(args))
}

func (s *Stmt) ExecContext(ctx context.Context, args []driver.NamedValue) (driver.Result, error) {
	if s.closed {
		return nil, errors.New("duckblood: statement is closed")
	}
	return s.conn.ExecContext(ctx, s.query, args)
}

func (s *Stmt) QueryContext(ctx context.Context, args []driver.NamedValue) (driver.Rows, error) {
	if s.closed {
		return nil, errors.New("duckblood: statement is closed")
	}
	return s.conn.QueryContext(ctx, s.query, args)
}

// Tx implements database/sql/driver.Tx.
type Tx struct {
	conn *Conn
	done bool
}

func (t *Tx) Commit() error {
	t.conn.mu.Lock()
	defer t.conn.mu.Unlock()
	if t.done {
		return errors.New("duckblood: transaction already finished")
	}
	t.done = true
	t.conn.inTx = false
	return nil
}

func (t *Tx) Rollback() error {
	t.conn.mu.Lock()
	defer t.conn.mu.Unlock()
	if t.done {
		return errors.New("duckblood: transaction already finished")
	}
	t.done = true
	t.conn.inTx = false
	return nil
}

// Rows implements database/sql/driver.Rows with typed column decoding.
type Rows struct {
	columns []ipcColumn
	rows    [][]any
	idx     int
	closed  bool
}

var (
	_ driver.Rows                           = (*Rows)(nil)
	_ driver.RowsColumnTypeDatabaseTypeName = (*Rows)(nil)
	_ driver.RowsColumnTypeScanType         = (*Rows)(nil)
)

func (r *Rows) Columns() []string {
	out := make([]string, len(r.columns))
	for i, c := range r.columns {
		out[i] = c.Name
	}
	return out
}

func (r *Rows) Close() error {
	r.closed = true
	return nil
}

func (r *Rows) ColumnTypeDatabaseTypeName(index int) string {
	if index < 0 || index >= len(r.columns) {
		return ""
	}
	return r.columns[index].Type
}

func (r *Rows) ColumnTypeScanType(index int) reflect.Type {
	if index < 0 || index >= len(r.columns) {
		return reflect.TypeOf((*any)(nil)).Elem()
	}
	switch strings.ToUpper(r.columns[index].Type) {
	case "BIGINT", "INTEGER", "INT", "INT64", "INT32", "SMALLINT", "TINYINT":
		return reflect.TypeOf(int64(0))
	case "DOUBLE", "FLOAT", "REAL", "FLOAT64", "FLOAT32":
		return reflect.TypeOf(float64(0))
	case "BOOLEAN", "BOOL":
		return reflect.TypeOf(false)
	case "VARCHAR", "TEXT", "STRING", "DATE", "TIMESTAMP", "BLOB":
		return reflect.TypeOf("")
	default:
		return reflect.TypeOf((*any)(nil)).Elem()
	}
}

func (r *Rows) Next(dest []driver.Value) error {
	if r.closed || r.idx >= len(r.rows) {
		return io.EOF
	}
	row := r.rows[r.idx]
	r.idx++
	for i := range dest {
		if i >= len(row) || row[i] == nil {
			dest[i] = nil
			continue
		}
		colType := ""
		if i < len(r.columns) {
			colType = strings.ToUpper(r.columns[i].Type)
		}
		v, err := decodeRowCell(row[i], colType)
		if err != nil {
			return err
		}
		dest[i] = v
	}
	return nil
}

func decodeRowCell(raw any, colType string) (driver.Value, error) {
	switch v := raw.(type) {
	case nil:
		return nil, nil
	case bool:
		return v, nil
	case string:
		return v, nil
	case json.Number:
		switch colType {
		case "DOUBLE", "FLOAT", "REAL", "FLOAT64", "FLOAT32":
			f, err := v.Float64()
			if err != nil {
				return nil, fmt.Errorf("duckblood: parse float %q: %w", v.String(), err)
			}
			return f, nil
		case "BIGINT", "INTEGER", "INT", "INT64", "INT32", "SMALLINT", "TINYINT":
			if n, err := v.Int64(); err == nil {
				return n, nil
			}
			f, err := v.Float64()
			if err != nil {
				return nil, fmt.Errorf("duckblood: parse int %q: %w", v.String(), err)
			}
			return int64(f), nil
		default:
			if n, err := v.Int64(); err == nil {
				return n, nil
			}
			f, err := v.Float64()
			if err != nil {
				return nil, fmt.Errorf("duckblood: parse number %q: %w", v.String(), err)
			}
			return f, nil
		}
	case float64:
		if colType == "BIGINT" || colType == "INTEGER" || colType == "INT" {
			return int64(v), nil
		}
		return v, nil
	default:
		b, err := json.Marshal(v)
		if err != nil {
			return fmt.Sprint(v), nil
		}
		return string(b), nil
	}
}

func execResultFromResponse(resp *ipcResponse) driver.Result {
	var affected int64
	if len(resp.Columns) == 1 && strings.EqualFold(resp.Columns[0].Name, "Count") && len(resp.Rows) == 1 && len(resp.Rows[0]) == 1 {
		switch v := resp.Rows[0][0].(type) {
		case json.Number:
			if n, err := v.Int64(); err == nil {
				affected = n
			}
		case string:
			if n, err := strconv.ParseInt(strings.Fields(v)[0], 10, 64); err == nil {
				affected = n
			}
		}
	}
	return driver.RowsAffected(affected)
}

func valuesToNamed(args []driver.Value) []driver.NamedValue {
	out := make([]driver.NamedValue, len(args))
	for i, v := range args {
		out[i] = driver.NamedValue{Ordinal: i + 1, Value: v}
	}
	return out
}

func namedValuesToParams(args []driver.NamedValue) ([]any, error) {
	if len(args) == 0 {
		return nil, nil
	}
	ordered := make([]driver.NamedValue, len(args))
	copy(ordered, args)
	sort.Slice(ordered, func(i, j int) bool {
		return ordered[i].Ordinal < ordered[j].Ordinal
	})
	params := make([]any, len(ordered))
	for i, nv := range ordered {
		val, err := normalizeParam(nv.Value)
		if err != nil {
			return nil, fmt.Errorf("duckblood: param %d: %w", nv.Ordinal, err)
		}
		params[i] = val
	}
	return params, nil
}

func normalizeParam(v any) (any, error) {
	if v == nil {
		return nil, nil
	}
	if valuer, ok := v.(driver.Valuer); ok {
		dv, err := valuer.Value()
		if err != nil {
			return nil, err
		}
		return normalizeParam(dv)
	}
	switch x := v.(type) {
	case bool:
		return x, nil
	case int:
		return int64(x), nil
	case int8:
		return int64(x), nil
	case int16:
		return int64(x), nil
	case int32:
		return int64(x), nil
	case int64:
		return x, nil
	case uint:
		return int64(x), nil
	case uint8:
		return int64(x), nil
	case uint16:
		return int64(x), nil
	case uint32:
		return int64(x), nil
	case uint64:
		if x > math.MaxInt64 {
			return strconv.FormatUint(x, 10), nil
		}
		return int64(x), nil
	case float32:
		f := float64(x)
		if math.IsNaN(f) || math.IsInf(f, 0) {
			return nil, nil
		}
		return f, nil
	case float64:
		if math.IsNaN(x) || math.IsInf(x, 0) {
			return nil, nil
		}
		return x, nil
	case string:
		return x, nil
	case []byte:
		return string(x), nil
	case time.Time:
		return x.UTC().Format("2006-01-02 15:04:05.999999"), nil
	default:
		return fmt.Sprint(x), nil
	}
}
