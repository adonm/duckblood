package duckblood

import (
	"context"
	"database/sql"
	"errors"
	"fmt"
	"strings"
)

// DefaultAppenderBatchSize matches DuckBlood's vectorized DataChunk size (2048 rows).
const DefaultAppenderBatchSize = 2048

// Appender streams batched rows directly into a DuckBlood table via the binary-equivalent
// `{"op":"append"}` IPC path without SQL parsing per row.
// API-compatible with `duckdb-go/v2` Appender (`NewAppenderFromConn`, `AppendRow`, `Flush`,
// `Close`, and `CloseWithCancel`).
type Appender struct {
	conn         *Conn
	ownedSQLConn *sql.Conn
	table        string
	batchSize    int
	buf          [][]any
	closed       bool
}

// NewAppenderFromConn creates a batched Appender bound to an existing `*sql.Conn`.
// The caller retains ownership of `conn`; closing the Appender does not close `conn`.
func NewAppenderFromConn(conn *sql.Conn, schema, table string) (*Appender, error) {
	if conn == nil {
		return nil, errors.New("duckblood: appender requires non-nil *sql.Conn")
	}
	tbl := strings.TrimSpace(table)
	if tbl == "" {
		return nil, errors.New("duckblood: appender requires non-empty table name")
	}
	sc := strings.TrimSpace(schema)
	if sc != "" && !strings.EqualFold(sc, "main") {
		tbl = sc + "." + tbl
	}

	var rawConn *Conn
	err := conn.Raw(func(driverConn any) error {
		dc, ok := driverConn.(*Conn)
		if !ok {
			return fmt.Errorf("duckblood: unexpected driver connection type %T", driverConn)
		}
		rawConn = dc
		return nil
	})
	if err != nil {
		return nil, err
	}

	return &Appender{
		conn:      rawConn,
		table:     tbl,
		batchSize: DefaultAppenderBatchSize,
		buf:       make([][]any, 0, DefaultAppenderBatchSize),
	}, nil
}

// NewAppender is a convenience helper that acquires a dedicated `*sql.Conn` from `db`
// and releases it when the Appender is closed via Close or CloseWithCancel.
func NewAppender(db *sql.DB, table string) (*Appender, error) {
	if db == nil {
		return nil, errors.New("duckblood: appender requires non-nil *sql.DB")
	}
	sqlConn, err := db.Conn(context.Background())
	if err != nil {
		return nil, err
	}
	app, err := NewAppenderFromConn(sqlConn, "", table)
	if err != nil {
		_ = sqlConn.Close()
		return nil, err
	}
	app.ownedSQLConn = sqlConn
	return app, nil
}

// AppendRow buffers one row in memory and auto-flushes every 2048 rows.
func (a *Appender) AppendRow(args ...any) error {
	if a.closed {
		return errors.New("duckblood: appender is closed")
	}
	row := make([]any, len(args))
	for i, arg := range args {
		v, err := normalizeParam(arg)
		if err != nil {
			return fmt.Errorf("duckblood: appender column %d: %w", i, err)
		}
		row[i] = v
	}
	a.buf = append(a.buf, row)
	if len(a.buf) >= a.batchSize {
		return a.Flush()
	}
	return nil
}

// Flush transmits all buffered rows to DuckBlood in a single `{"op":"append"}` RPC.
func (a *Appender) Flush() error {
	if a.closed {
		return errors.New("duckblood: appender is closed")
	}
	if len(a.buf) == 0 {
		return nil
	}
	_, err := a.conn.roundTrip(context.Background(), ipcRequest{
		Op:    "append",
		Table: a.table,
		Rows:  a.buf,
	})
	if err != nil {
		return err
	}
	// Reset slice length while retaining backing array to minimize GC pressure.
	for i := range a.buf {
		a.buf[i] = nil
	}
	a.buf = a.buf[:0]
	return nil
}

// Close flushes any remaining buffered rows and closes the Appender.
func (a *Appender) Close() error {
	if a.closed {
		return nil
	}
	flushErr := a.Flush()
	a.closed = true
	a.buf = nil
	var connErr error
	if a.ownedSQLConn != nil {
		connErr = a.ownedSQLConn.Close()
		a.ownedSQLConn = nil
	}
	if flushErr != nil {
		return flushErr
	}
	return connErr
}

// CloseWithCancel discards any unflushed buffered rows without flushing them,
// matching `duckdb-go/v2` Appender cancellation semantics.
func (a *Appender) CloseWithCancel() error {
	if a.closed {
		return nil
	}
	a.closed = true
	a.buf = nil
	if a.ownedSQLConn != nil {
		err := a.ownedSQLConn.Close()
		a.ownedSQLConn = nil
		return err
	}
	return nil
}
