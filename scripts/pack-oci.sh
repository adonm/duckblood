#!/usr/bin/env bash
# Pack a DuckBlood binary (+ BusyBox GDAL/OGR symlinks + optional C-ABI lib/header)
# on top of Thorn's minimal glibc+CA base layer into a Docker/crane-compatible OCI tarball.
set -euo pipefail

BIN=""
LIB=""
HEADER=""
BASE_DIR=""
TAG="duckblood:local"
OUT=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --bin) BIN="$2"; shift 2 ;;
        --lib) LIB="$2"; shift 2 ;;
        --header) HEADER="$2"; shift 2 ;;
        --base) BASE_DIR="$2"; shift 2 ;;
        --tag) TAG="$2"; shift 2 ;;
        -o|--output) OUT="$2"; shift 2 ;;
        *) echo "usage: pack-oci.sh --bin PATH [--lib PATH] [--header PATH] --base DIR [--tag REF] -o OUT.tar" >&2; exit 2 ;;
    esac
done

if [[ -z "$BIN" || -z "$BASE_DIR" || -z "$OUT" ]]; then
    echo "ERROR: --bin, --base, and -o are required" >&2
    exit 2
fi
test -x "$BIN"
test -s "$BASE_DIR/base-layer.tar"
test -s "$BASE_DIR/base-layer.diffid"

WORK="$(mktemp -d "${TMPDIR:-/tmp}/duckblood-oci.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT

APP_ROOT="$WORK/app"
mkdir -p "$APP_ROOT/usr/local/bin" "$APP_ROOT/usr/local/lib" "$APP_ROOT/usr/local/include"
cp "$BIN" "$APP_ROOT/usr/local/bin/duckblood"
chmod 755 "$APP_ROOT/usr/local/bin/duckblood"

for tool in ogr2ogr ogrinfo gdalinfo gdal_translate gdalwarp gdaladdo gdal; do
    ln -s duckblood "$APP_ROOT/usr/local/bin/${tool}"
done

if [[ -n "$LIB" && -f "$LIB" ]]; then
    cp "$LIB" "$APP_ROOT/usr/local/lib/libduckblood.so"
    chmod 755 "$APP_ROOT/usr/local/lib/libduckblood.so"
fi
if [[ -n "$HEADER" && -f "$HEADER" ]]; then
    cp "$HEADER" "$APP_ROOT/usr/local/include/duckblood.h"
    chmod 644 "$APP_ROOT/usr/local/include/duckblood.h"
fi

STAGE="$WORK/tar"
mkdir -p "$STAGE/blobs"

BASE_SHA="$(cat "$BASE_DIR/base-layer.diffid")"
cp "$BASE_DIR/base-layer.tar" "$STAGE/blobs/${BASE_SHA}.tar"

(cd "$APP_ROOT" && tar -cf "$WORK/app-layer.tar" usr)
APP_SHA="$(sha256sum "$WORK/app-layer.tar" | awk '{print $1}')"
mv "$WORK/app-layer.tar" "$STAGE/blobs/${APP_SHA}.tar"

cat > "$WORK/config.json" <<EOF
{
  "architecture": "amd64",
  "os": "linux",
  "created": "1970-01-01T00:00:00Z",
  "config": {
    "User": "65532:65532",
    "Env": [
      "PATH=/usr/local/bin:/usr/bin:/bin",
      "SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt"
    ],
    "Entrypoint": ["/usr/local/bin/duckblood"],
    "Cmd": ["--help"],
    "Labels": {
      "org.opencontainers.image.title": "DuckBlood",
      "org.opencontainers.image.description": "Vectorized columnar SQL OLAP & geospatial engine + GDAL/OGR CLI in 100% pure Blood",
      "org.opencontainers.image.source": "https://github.com/adonm/duckblood",
      "org.opencontainers.image.licenses": "Apache-2.0"
    }
  },
  "rootfs": {
    "type": "layers",
    "diff_ids": [
      "sha256:${BASE_SHA}",
      "sha256:${APP_SHA}"
    ]
  },
  "history": [
    {"created": "1970-01-01T00:00:00Z", "created_by": "thorn/oci-base.js (glibc + ca-certificates)"},
    {"created": "1970-01-01T00:00:00Z", "created_by": "thorn/image.js (duckblood + BusyBox GDAL/OGR symlinks + C-ABI)"}
  ]
}
EOF

CFG_SHA="$(sha256sum "$WORK/config.json" | awk '{print $1}')"
mv "$WORK/config.json" "$STAGE/${CFG_SHA}.json"

cat > "$STAGE/manifest.json" <<EOF
[
  {
    "Config": "${CFG_SHA}.json",
    "RepoTags": ["${TAG}"],
    "Layers": [
      "blobs/${BASE_SHA}.tar",
      "blobs/${APP_SHA}.tar"
    ]
  }
]
EOF

mkdir -p "$(dirname "$OUT")"
(cd "$STAGE" && tar -cf "$WORK/image.tar" "${CFG_SHA}.json" manifest.json blobs)
mv "$WORK/image.tar" "$OUT"
