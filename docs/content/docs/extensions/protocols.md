---
title: Wire Protocols, Go Driver & C-ABI
description: Dual-protocol Chargewire 1.0 + DuckDB Quack v3 server, pure-Go database/sql driver, and zero-unsafe C-ABI v2.
---

## Dual-Protocol Pure-Blood Server (`--serve`)

A single pure-Blood HTTP/1.1 listener (`adapters/chargewire` + `adapters/quack` + `app/proto_server.blood`) speaks two protocols simultaneously on the same port:

- **Chargewire 1.0:** Arrow IPC streams (`None`/`LZ4_FRAME`/`ZSTD`), Flight SQL metadata, single/multipart bulk ingest, prepared statements, sessions, and transactions — verified against official `libadbc_driver_chargewire.so` and `chargewire-conformance` (**138/138 = 100%**).
- **DuckDB Quack v3 (`POST /quack`):** DuckDB v2.0.1 `BinarySerializer` V2_0_0 RPC, `ATTACH` catalog, `FETCH` pagination, and `SEND_DATA` bulk upload — verified live against official `duckdb v2.0.1` (`LOAD quack; ATTACH 'quack:...'`).

## Language Bindings

- **Pure-Go Driver (`bindings/go`):** `CGO_ENABLED=0` `database/sql` driver + binary `Appender` over `--serve-ipc`.
- **C-ABI v2 (`bindings/capi`):** Zero-`unsafe` 29-export shared library (`libduckblood.so` + `duckblood.h`) following `bsqlite.cabi` buffer conventions.
