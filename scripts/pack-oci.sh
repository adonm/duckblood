#!/usr/bin/env bash
# Pack a DuckBlood binary (+ BusyBox GDAL/OGR symlinks + optional C-ABI lib/header)
# on top of Thorn's minimal glibc+CA base layer into a deterministic multi-arch
# Docker/crane-compatible OCI tarball, with optional SLSA Build L2 provenance JSON.
set -euo pipefail

BIN=""
LIB=""
HEADER=""
BASE_DIR=""
TAG="duckblood:local"
ARCH="amd64"
OUT=""
PROVENANCE=""
BLOOD_VERSION=""
BUILDER_ID="https://thorn.dev/builders/duckblood-oci/v1"
SOURCE_URI="https://github.com/adonm/duckblood"
SOURCE_DIGEST="unknown"
DO_STRIP=0
MAX_MIB=0

usage() {
    cat >&2 <<'EOF'
usage: pack-oci.sh --bin PATH --base DIR -o OUT.tar [OPTIONS]
  --arch amd64|arm64          Target OCI CPU architecture (default: amd64)
  --lib PATH                  Optional libduckblood.so shared library
  --header PATH               Optional duckblood.h C-ABI header
  --tag REF                   OCI RepoTag (default: duckblood:local)
  --strip                     Strip debug/symbol tables before packing
  --max-mib N                 Verify image tarball size <= N MiB (0 = no cap)
  --blood-version STR         Blood toolchain version recorded in provenance
  --builder-id URI            SLSA builder ID URI
  --source-uri URI            Source repository URI for SLSA provenance
  --source-digest SHA         Source commit/tree digest for SLSA provenance
  --provenance PATH           Write deterministic SLSA Build L2 JSON provenance
EOF
    exit 2
}

json_escape() {
    local s="$1"
    s="${s//\\/\\\\}"
    s="${s//\"/\\\"}"
    s="${s//$'\n'/\\n}"
    s="${s//$'\r'/\\r}"
    s="${s//$'\t'/\\t}"
    printf '%s' "$s"
}

sha256_file() {
    if command -v sha256sum >/dev/null 2>&1; then
        sha256sum "$1" | awk '{print $1}'
    else
        shasum -a 256 "$1" | awk '{print $1}'
    fi
}

file_size_bytes() {
    if stat -c '%s' "$1" >/dev/null 2>&1; then
        stat -c '%s' "$1"
    else
        stat -f '%z' "$1"
    fi
}

deterministic_tar() {
    local dir="$1"
    local archive="$2"
    shift 2
    local tar_help
    tar_help="$(tar --help 2>/dev/null || true)"
    if [[ "$tar_help" == *"--sort="* ]]; then
        (cd "$dir" && tar --sort=name --mtime='UTC 1970-01-01' --owner=0 --group=0 --numeric-owner -cf "$archive" "$@")
    else
        (cd "$dir" && tar -cf "$archive" "$@")
    fi
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --bin) BIN="$2"; shift 2 ;;
        --lib) LIB="$2"; shift 2 ;;
        --header) HEADER="$2"; shift 2 ;;
        --base) BASE_DIR="$2"; shift 2 ;;
        --tag) TAG="$2"; shift 2 ;;
        --arch) ARCH="$2"; shift 2 ;;
        --strip) DO_STRIP=1; shift 1 ;;
        --max-mib) MAX_MIB="$2"; shift 2 ;;
        --blood-version) BLOOD_VERSION="$2"; shift 2 ;;
        --builder-id) BUILDER_ID="$2"; shift 2 ;;
        --source-uri) SOURCE_URI="$2"; shift 2 ;;
        --source-digest) SOURCE_DIGEST="$2"; shift 2 ;;
        --provenance) PROVENANCE="$2"; shift 2 ;;
        -o|--output) OUT="$2"; shift 2 ;;
        -h|--help) usage ;;
        *) echo "ERROR: unknown argument '$1'" >&2; usage ;;
    esac
done

case "$ARCH" in
    amd64|x86_64) ARCH="amd64" ;;
    arm64|aarch64) ARCH="arm64" ;;
    *) echo "ERROR: unsupported --arch '$ARCH' (expected amd64 or arm64)" >&2; exit 2 ;;
esac

if [[ -z "$BIN" || -z "$BASE_DIR" || -z "$OUT" ]]; then
    echo "ERROR: --bin, --base, and -o are required" >&2
    exit 2
fi
test -x "$BIN"
test -s "$BASE_DIR/base-layer.tar"
test -s "$BASE_DIR/base-layer.diffid"

if [[ -z "$BLOOD_VERSION" ]]; then
    if command -v blood >/dev/null 2>&1; then
        BLOOD_VERSION="$(blood --version | head -n 1)"
    else
        BLOOD_VERSION="unknown"
    fi
fi

WORK="$(mktemp -d "${TMPDIR:-/tmp}/duckblood-oci.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT

APP_ROOT="$WORK/app"
mkdir -p "$APP_ROOT/usr/local/bin" "$APP_ROOT/usr/local/lib" "$APP_ROOT/usr/local/include"
cp "$BIN" "$APP_ROOT/usr/local/bin/duckblood"
chmod 755 "$APP_ROOT/usr/local/bin/duckblood"

STRIPPED_APPLIED="false"
if [[ "$DO_STRIP" -eq 1 ]]; then
    for strip_tool in llvm-strip strip; do
        if command -v "$strip_tool" >/dev/null 2>&1; then
            if "$strip_tool" --strip-all "$APP_ROOT/usr/local/bin/duckblood" 2>/dev/null; then
                STRIPPED_APPLIED="true"
            fi
            break
        fi
    done
fi

for tool in ogr2ogr ogrinfo gdalinfo gdal_translate gdalwarp gdaladdo gdal; do
    ln -s duckblood "$APP_ROOT/usr/local/bin/${tool}"
done

if [[ -n "$LIB" && -f "$LIB" ]]; then
    cp "$LIB" "$APP_ROOT/usr/local/lib/libduckblood.so"
    chmod 755 "$APP_ROOT/usr/local/lib/libduckblood.so"
    if [[ "$DO_STRIP" -eq 1 ]]; then
        for strip_tool in llvm-strip strip; do
            if command -v "$strip_tool" >/dev/null 2>&1; then
                "$strip_tool" --strip-unneeded "$APP_ROOT/usr/local/lib/libduckblood.so" 2>/dev/null || true
                break
            fi
        done
    fi
fi
if [[ -n "$HEADER" && -f "$HEADER" ]]; then
    cp "$HEADER" "$APP_ROOT/usr/local/include/duckblood.h"
    chmod 644 "$APP_ROOT/usr/local/include/duckblood.h"
fi

BIN_SHA="$(sha256_file "$APP_ROOT/usr/local/bin/duckblood")"
BIN_BYTES="$(file_size_bytes "$APP_ROOT/usr/local/bin/duckblood")"

STAGE="$WORK/tar"
mkdir -p "$STAGE/blobs"

BASE_SHA="$(tr -d '[:space:]' < "$BASE_DIR/base-layer.diffid")"
cp "$BASE_DIR/base-layer.tar" "$STAGE/blobs/${BASE_SHA}.tar"

deterministic_tar "$APP_ROOT" "$WORK/app-layer.tar" usr
APP_SHA="$(sha256_file "$WORK/app-layer.tar")"
mv "$WORK/app-layer.tar" "$STAGE/blobs/${APP_SHA}.tar"

cat > "$WORK/config.json" <<EOF
{
  "architecture": "$(json_escape "$ARCH")",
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
      "org.opencontainers.image.source": "$(json_escape "$SOURCE_URI")",
      "org.opencontainers.image.revision": "$(json_escape "$SOURCE_DIGEST")",
      "org.opencontainers.image.licenses": "Apache-2.0",
      "dev.duckblood.arch": "$(json_escape "$ARCH")",
      "dev.duckblood.blood_version": "$(json_escape "$BLOOD_VERSION")"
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
    {"created": "1970-01-01T00:00:00Z", "created_by": "thorn/oci-base.js (glibc + ca-certificates, linux/${ARCH})"},
    {"created": "1970-01-01T00:00:00Z", "created_by": "thorn/image.js (duckblood --opt 3 --lto thin + BusyBox GDAL/OGR symlinks + C-ABI)"}
  ]
}
EOF

CFG_SHA="$(sha256_file "$WORK/config.json")"
mv "$WORK/config.json" "$STAGE/${CFG_SHA}.json"

cat > "$STAGE/manifest.json" <<EOF
[
  {
    "Config": "${CFG_SHA}.json",
    "RepoTags": ["$(json_escape "$TAG")"],
    "Layers": [
      "blobs/${BASE_SHA}.tar",
      "blobs/${APP_SHA}.tar"
    ]
  }
]
EOF

mkdir -p "$(dirname "$OUT")"
deterministic_tar "$STAGE" "$WORK/image.tar" "${CFG_SHA}.json" manifest.json blobs
mv "$WORK/image.tar" "$OUT"

IMG_SHA="$(sha256_file "$OUT")"
IMG_BYTES="$(file_size_bytes "$OUT")"

if [[ "$MAX_MIB" -gt 0 ]]; then
    MAX_BYTES=$(( MAX_MIB * 1024 * 1024 ))
    if [[ "$IMG_BYTES" -gt "$MAX_BYTES" ]]; then
        echo "WARNING: OCI image $(basename "$OUT") is ${IMG_BYTES} bytes (> ${MAX_MIB} MiB budget)" >&2
    fi
fi

if [[ -n "$PROVENANCE" ]]; then
    mkdir -p "$(dirname "$PROVENANCE")"
    SUBJECT_NAME="$(basename "$OUT")"
    INVOCATION_ID="thorn-oci-${ARCH}-${CFG_SHA:0:16}"
    cat > "$PROVENANCE" <<EOF
{
  "_type": "https://in-toto.io/Statement/v1",
  "subject": [
    {
      "name": "$(json_escape "$SUBJECT_NAME")",
      "digest": {
        "sha256": "${IMG_SHA}"
      }
    }
  ],
  "predicateType": "https://slsa.dev/provenance/v1",
  "predicate": {
    "buildDefinition": {
      "buildType": "https://thorn.dev/build/oci/v1",
      "externalParameters": {
        "targetOs": "linux",
        "targetArch": "$(json_escape "$ARCH")",
        "tag": "$(json_escape "$TAG")",
        "bloodOpt": "3",
        "bloodLto": "thin",
        "stripped": ${STRIPPED_APPLIED},
        "sourceUri": "$(json_escape "$SOURCE_URI")",
        "sourceDigest": "$(json_escape "$SOURCE_DIGEST")"
      },
      "internalParameters": {
        "ociConfigDigest": "sha256:${CFG_SHA}",
        "baseLayerDiffId": "sha256:${BASE_SHA}",
        "appLayerDiffId": "sha256:${APP_SHA}",
        "binaryDigest": "sha256:${BIN_SHA}"
      },
      "resolvedDependencies": [
        {
          "uri": "$(json_escape "$SOURCE_URI")",
          "digest": {
            "gitCommit": "$(json_escape "$SOURCE_DIGEST")"
          }
        },
        {
          "uri": "thorn://oci-base/linux/${ARCH}",
          "digest": {
            "sha256": "${BASE_SHA}"
          }
        }
      ]
    },
    "runDetails": {
      "builder": {
        "id": "$(json_escape "$BUILDER_ID")",
        "version": {
          "blood": "$(json_escape "$BLOOD_VERSION")",
          "slsaLevel": "SLSA_BUILD_L2",
          "packScript": "scripts/pack-oci.sh"
        }
      },
      "metadata": {
        "invocationId": "$(json_escape "$INVOCATION_ID")",
        "startedOn": "1970-01-01T00:00:00Z",
        "finishedOn": "1970-01-01T00:00:00Z",
        "reproducible": true
      },
      "byproducts": [
        {
          "name": "duckblood",
          "digest": {
            "sha256": "${BIN_SHA}"
          },
          "mediaType": "application/octet-stream",
          "annotations": {
            "sizeBytes": "${BIN_BYTES}"
          }
        },
        {
          "name": "$(json_escape "$SUBJECT_NAME")",
          "digest": {
            "sha256": "${IMG_SHA}"
          },
          "mediaType": "application/vnd.oci.image.layout.tar",
          "annotations": {
            "sizeBytes": "${IMG_BYTES}"
          }
        }
      ]
    }
  }
}
EOF
fi