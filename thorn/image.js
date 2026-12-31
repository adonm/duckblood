// Full hermetic multi-arch (linux-amd64 / linux-arm64) distroless OCI container
// image build for DuckBlood via Thorn (no Dockerfile, no Docker daemon).
// Outputs:
//   $out/duckblood-image.tar       (OCI/Docker tarball, <=18 MiB stripped target)
//   $out/duckblood-image.slsa.json (deterministic SLSA Build L2 provenance)
// Load locally: `docker load -i "$(thorn build thorn/image.js)/duckblood-image.tar"`
// Push via crane: `thorn run -- crane push "$(thorn build thorn/image.js)/duckblood-image.tar" <ref>`
const archMap = {
  "linux-amd64": {
    ociArch: "amd64",
    bloodTarget: "x86_64-unknown-linux-gnu",
    ccTool: "./clang.js",
    bloodCc: "clang",
  },
  "linux-arm64": {
    ociArch: "arm64",
    bloodTarget: "aarch64-unknown-linux-gnu",
    ccTool: "gcc-bootstrap",
    bloodCc: "gcc",
  },
}

const archSpec = archMap[thorn.platform]
if (!archSpec) {
  throw new Error(
    `thorn/image.js supports linux-amd64 and linux-arm64, not ${thorn.platform}`
  )
}

const blood = thorn.import("./blood.js")
const cc = thorn.import(archSpec.ccTool)
const ociBase = thorn.import("./oci-base.js")
const libc = thorn.import("libc")

// Phase 1 (network): fetch locked Blood packages into an immutable Thorn store output.
const deps = thorn.build({
  name: `duckblood-pkgs-${archSpec.ociArch}`,
  version: "0.26.0",
  source: "..",
  tools: [blood],
  network: true,
  script: `
    blood pkg fetch
    mkdir -p "$out"
    cp -R .blood/pkgs "$out/pkgs"
  `,
})

// Phase 2 (offline): compile duckblood + C-ABI with --opt 3 --lto thin, strip symbols,
// pack distroless OCI tarball, and emit deterministic SLSA Build L2 provenance.
export default thorn.build({
  name: `duckblood-image-${archSpec.ociArch}`,
  version: "0.26.0",
  source: "..",
  tools: [blood, cc],
  requires: [libc],
  env: {
    DEPS: deps.path(),
    OCI_BASE: ociBase.path("share/duckblood-oci"),
    OCI_ARCH: archSpec.ociArch,
    BLOOD_TARGET: archSpec.bloodTarget,
    BLOOD_CC: archSpec.bloodCc,
  },
  script: `
    set -eu
    mkdir -p .blood .tmp "$out"
    cp -R "$DEPS/pkgs" .blood/pkgs
    chmod -R u+w .blood/pkgs

    BLOOD_VER="$(blood --version | head -n 1)"

    blood build duckblood.main \
      --opt 3 \
      --lto thin \
      -o .tmp/duckblood

    if [ -d bindings/capi ]; then
      blood build duckblood_capi \
        --emit cdylib \
        --opt 3 \
        --lto thin \
        --rt-prefix duckblood \
        --emit-header .tmp/duckblood.h \
        -o .tmp/libduckblood.so
    fi

    # Strip debug and symbol tables to hit the <=18 MiB distroless footprint target.
    for tool in llvm-strip strip; do
      if command -v "$tool" >/dev/null 2>&1; then
        "$tool" --strip-all .tmp/duckblood || true
        if [ -f .tmp/libduckblood.so ]; then
          "$tool" --strip-unneeded .tmp/libduckblood.so || true
        fi
        break
      fi
    done

    SRC_DIGEST="$(git rev-parse HEAD 2>/dev/null || echo "unknown")"

    bash scripts/pack-oci.sh \
      --arch "$OCI_ARCH" \
      --bin .tmp/duckblood \
      --lib .tmp/libduckblood.so \
      --header bindings/capi/duckblood.h \
      --base "$OCI_BASE" \
      --tag "duckblood:local-$OCI_ARCH" \
      --strip \
      --max-mib 18 \
      --blood-version "$BLOOD_VER" \
      --builder-id "https://thorn.dev/builders/duckblood-oci/v1" \
      --source-uri "https://github.com/adonm/duckblood" \
      --source-digest "$SRC_DIGEST" \
      --provenance "$out/duckblood-image.slsa.json" \
      -o "$out/duckblood-image.tar"
  `,
})