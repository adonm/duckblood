# syntax=docker/dockerfile:1.7
# Multi-stage pure-Blood build for DuckBlood (CLI + BusyBox GDAL/OGR symlinks + C-ABI lib).
# Resulting image is ~32 MiB on gcr.io/distroless/base-debian12:nonroot (glibc + libm + CA certs only).

ARG BLOOD_VERSION=0.0.19
ARG BLOOD_CPU=generic

FROM --platform=$BUILDPLATFORM debian:bookworm-slim AS source
WORKDIR /src
COPY . .

FROM debian:bookworm-slim AS builder
ARG BLOOD_VERSION
ARG BLOOD_CPU
ARG TARGETARCH

RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates curl clang lld xz-utils \
    && rm -rf /var/lib/apt/lists/*

# Install pinned Blood toolchain matching TARGETARCH (amd64 -> linux-x86_64, arm64 -> linux-arm64)
RUN set -eu; \
    case "${TARGETARCH}" in \
      amd64) host="linux-x86_64" ;; \
      arm64) host="linux-arm64" ;; \
      *) echo "unsupported TARGETARCH: ${TARGETARCH}" >&2; exit 1 ;; \
    esac; \
    mkdir -p /opt/blood; \
    curl -fsSL "https://github.com/anomalyco/blood/releases/download/v${BLOOD_VERSION}/blood-${BLOOD_VERSION}-${host}.tar.gz" \
      | tar -xz -C /opt/blood --strip-components=0; \
    if [ -d /opt/blood/bin ]; then ln -sf /opt/blood/bin/blood /usr/local/bin/blood; else ln -sf /opt/blood/blood /usr/local/bin/blood; fi; \
    blood --version

WORKDIR /src
COPY --from=source /src /src

RUN --mount=type=cache,target=/root/.blood \
    set -eu; \
    export BLOOD_CC=clang; \
    if [ "${TARGETARCH}" = "arm64" ]; then export BLOOD_CPU="${BLOOD_CPU}"; fi; \
    blood pkg fetch; \
    mkdir -p /rootfs/usr/local/bin /rootfs/usr/local/lib /rootfs/usr/local/include; \
    blood build duckblood.main -o /rootfs/usr/local/bin/duckblood; \
    if [ -d bindings/capi ]; then \
      blood build duckblood_capi --emit cdylib --rt-prefix duckblood \
        --emit-header /rootfs/usr/local/include/duckblood.h \
        -o /rootfs/usr/local/lib/libduckblood.so; \
    fi; \
    # BusyBox-style multi-call GDAL/OGR symlinks over the same single binary! \
    for tool in ogr2ogr ogrinfo gdalinfo gdal_translate gdalwarp gdaladdo gdal; do \
      ln -s duckblood "/rootfs/usr/local/bin/${tool}"; \
    done; \
    ldd /rootfs/usr/local/bin/duckblood

FROM gcr.io/distroless/base-debian12:nonroot AS runtime
LABEL org.opencontainers.image.title="DuckBlood" \
      org.opencontainers.image.description="Vectorized columnar SQL OLAP & geospatial engine + GDAL/OGR CLI in 100% pure Blood" \
      org.opencontainers.image.source="https://github.com/adonm/duckblood" \
      org.opencontainers.image.licenses="Apache-2.0"

COPY --from=builder /rootfs/usr/local/bin/ /usr/local/bin/
COPY --from=builder /rootfs/usr/local/lib/ /usr/local/lib/
COPY --from=builder /rootfs/usr/local/include/ /usr/local/include/

ENTRYPOINT ["/usr/local/bin/duckblood"]
CMD ["--help"]
