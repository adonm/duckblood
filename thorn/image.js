// Full hermetic Linux x86-64 OCI container image build for DuckBlood via Thorn
// (no Dockerfile, no Docker daemon). Output: $out/duckblood-image.tar
// Load locally with `docker load -i "$(thorn build thorn/image.js)/duckblood-image.tar"`
// or push with `thorn run -- crane push "$(thorn build thorn/image.js)/duckblood-image.tar" <ref>`.
if (thorn.platform !== "linux-amd64") {
  throw new Error(`thorn/image.js is linux-amd64 only (got ${thorn.platform})`)
}

const blood = thorn.import("./blood.js")
const clang = thorn.import("./clang.js")
const ociBase = thorn.import("./oci-base.js")
const libc = thorn.import("libc")

// Phase 1 (network): fetch locked Blood packages into an immutable Thorn store output.
const deps = thorn.build({
  name: "duckblood-pkgs",
  version: "0.1.0",
  source: "..",
  tools: [blood],
  network: true,
  script: `
    blood pkg fetch
    mkdir -p "$out"
    cp -R .blood/pkgs "$out/pkgs"
  `,
})

// Phase 2 (offline): compile duckblood + C-ABI library and pack into OCI tarball.
export default thorn.build({
  name: "duckblood-image",
  version: "0.1.0",
  source: "..",
  tools: [blood, clang],
  requires: [libc],
  env: {
    DEPS: deps.path(),
    OCI_BASE: ociBase.path("share/duckblood-oci"),
    BLOOD_CC: "clang",
  },
  script: `
    mkdir -p .blood .tmp
    cp -R "$DEPS/pkgs" .blood/pkgs
    chmod -R u+w .blood/pkgs

    blood build duckblood.main -o .tmp/duckblood
    if [ -d bindings/capi ]; then
      blood build duckblood_capi --emit cdylib --rt-prefix duckblood \
        --emit-header .tmp/duckblood.h \
        -o .tmp/libduckblood.so
    fi

    mkdir -p "$out"
    bash scripts/pack-oci.sh \
      --bin .tmp/duckblood \
      --lib .tmp/libduckblood.so \
      --header bindings/capi/duckblood.h \
      --base "$OCI_BASE" \
      --tag duckblood:local \
      -o "$out/duckblood-image.tar"
  `,
})
