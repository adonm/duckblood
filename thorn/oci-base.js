// Minimal distroless-equivalent Linux x86-64 OCI base layer built purely by Thorn
// from pinned glibc (libc@2.36) + Mozilla CA certificates (nonroot 65532:65532).
if (thorn.platform !== "linux-amd64") {
  throw new Error(`thorn/oci-base.js is linux-amd64 only (got ${thorn.platform})`)
}

const libc = thorn.import("libc")
const certs = thorn.import("./ca-certs.js")

export default thorn.build({
  name: "duckblood-oci-base",
  version: "1.0.0",
  env: {
    LIBC: libc.path(),
    CERTS: certs.path(),
  },
  script: `
    ROOT="$PWD/rootfs"
    mkdir -p "$ROOT/etc/ssl/certs" "$ROOT/lib/x86_64-linux-gnu" "$ROOT/lib64" "$ROOT/tmp"
    chmod 1777 "$ROOT/tmp"

    for lib in \
      ld-linux-x86-64.so.2 \
      libc.so.6 \
      libm.so.6 \
      libdl.so.2 \
      libpthread.so.0 \
      librt.so.1 \
      libresolv.so.2 \
      libnss_dns.so.2 \
      libnss_files.so.2
    do
      if [ -e "$LIBC/lib/x86_64-linux-gnu/$lib" ]; then
        cp -L "$LIBC/lib/x86_64-linux-gnu/$lib" "$ROOT/lib/x86_64-linux-gnu/$lib"
      fi
    done
    ln -s ../lib/x86_64-linux-gnu/ld-linux-x86-64.so.2 "$ROOT/lib64/ld-linux-x86-64.so.2"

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
    (cd "$ROOT" && tar -cf "$out/share/duckblood-oci/base-layer.tar" \
      etc lib lib64 tmp)
    sha256sum "$out/share/duckblood-oci/base-layer.tar" | awk '{print $1}' > "$out/share/duckblood-oci/base-layer.diffid"

    cat > "$out/bin/duckblood-oci-base" <<'EOF'
#!/bin/sh
cd "$(dirname "$0")/../share/duckblood-oci" && pwd
EOF
    chmod 755 "$out/bin/duckblood-oci-base"
  `,
})
