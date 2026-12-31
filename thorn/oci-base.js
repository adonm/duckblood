// Minimal distroless-equivalent Linux (amd64 / arm64) OCI base layer built purely by Thorn
// from pinned glibc + Mozilla CA certificates (nonroot 65532:65532).
const archConfigMap = {
  "linux-amd64": {
    ociArch: "amd64",
    multiarch: "x86_64-linux-gnu",
    loader: "ld-linux-x86-64.so.2",
    loaderLinkDir: "lib64",
  },
  "linux-arm64": {
    ociArch: "arm64",
    multiarch: "aarch64-linux-gnu",
    loader: "ld-linux-aarch64.so.1",
    loaderLinkDir: "lib",
  },
}
const archCfg = archConfigMap[thorn.platform]
if (!archCfg) {
  throw new Error(
    `thorn/oci-base.js supports linux-amd64 and linux-arm64, not ${thorn.platform}`
  )
}

const libc = thorn.import("libc")
const certs = thorn.import("./ca-certs.js")

export default thorn.build({
  name: `duckblood-oci-base-${archCfg.ociArch}`,
  version: "1.1.0",
  env: {
    LIBC: libc.path(),
    CERTS: certs.path(),
    MULTIARCH: archCfg.multiarch,
    LOADER: archCfg.loader,
    LOADER_LINK_DIR: archCfg.loaderLinkDir,
    OCI_ARCH: archCfg.ociArch,
  },
  script: `
    ROOT="$PWD/rootfs"
    mkdir -p "$ROOT/etc/ssl/certs" "$ROOT/lib/$MULTIARCH" "$ROOT/$LOADER_LINK_DIR" "$ROOT/tmp"
    chmod 1777 "$ROOT/tmp"

    for lib in \
      "$LOADER" \
      libc.so.6 \
      libm.so.6 \
      libdl.so.2 \
      libpthread.so.0 \
      librt.so.1 \
      libresolv.so.2 \
      libnss_dns.so.2 \
      libnss_files.so.2
    do
      if [ -e "$LIBC/lib/$MULTIARCH/$lib" ]; then
        cp -L "$LIBC/lib/$MULTIARCH/$lib" "$ROOT/lib/$MULTIARCH/$lib"
      elif [ -e "$LIBC/lib/$lib" ]; then
        cp -L "$LIBC/lib/$lib" "$ROOT/lib/$MULTIARCH/$lib"
      fi
    done

    if [ "$LOADER_LINK_DIR" = "lib64" ]; then
      ln -sf "../lib/$MULTIARCH/$LOADER" "$ROOT/lib64/$LOADER"
    else
      ln -sf "$MULTIARCH/$LOADER" "$ROOT/lib/$LOADER"
    fi

    cp "$CERTS/etc/ssl/certs/ca-certificates.crt" "$ROOT/etc/ssl/certs/ca-certificates.crt"

    cat > "$ROOT/etc/passwd" <<'EOF'
root:x:0:0:root:/root:/sbin/nologin
nonroot:x:65532:65532:nonroot:/home/nonroot:/sbin/nologin
EOF
    cat > "$ROOT/etc/group" <<'EOF'
root:x:0:
nonroot:x:65532:
EOF
    cat > "$ROOT/etc/nsswitch.conf" <<'EOF'
passwd: files
group: files
hosts: files dns
EOF

    mkdir -p "$out/bin" "$out/share/duckblood-oci"
    TAR_DIRS="etc lib tmp"
    if [ -d "$ROOT/lib64" ]; then TAR_DIRS="$TAR_DIRS lib64"; fi
    TAR_FLAGS=""
    if tar --help 2>/dev/null | grep -q -- '--sort='; then
      TAR_FLAGS="--sort=name --mtime=UTC 1970-01-01 --owner=0 --group=0 --numeric-owner"
    fi
    if [ -n "$TAR_FLAGS" ]; then
      (cd "$ROOT" && tar --sort=name --mtime='UTC 1970-01-01' --owner=0 --group=0 --numeric-owner \
        -cf "$out/share/duckblood-oci/base-layer.tar" $TAR_DIRS)
    else
      (cd "$ROOT" && tar -cf "$out/share/duckblood-oci/base-layer.tar" $TAR_DIRS)
    fi
    sha256sum "$out/share/duckblood-oci/base-layer.tar" | awk '{print $1}' > "$out/share/duckblood-oci/base-layer.diffid"
    printf '%s\n' "$OCI_ARCH" > "$out/share/duckblood-oci/base-layer.arch"

    cat > "$out/bin/duckblood-oci-base" <<'EOF'
#!/bin/sh
cd "$(dirname "$0")/../share/duckblood-oci" && pwd
EOF
    chmod 755 "$out/bin/duckblood-oci-base"
  `,
})