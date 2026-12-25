// Prebuilt `just` command runner binary (static musl on Linux, native on macOS)
// so `project.js` never builds Rust/GCC from source.
const version = "1.60.0"
const mac = thorn.platform === "darwin-arm64"
if (!mac && thorn.platform !== "linux-amd64") {
  throw new Error(`just ${version} via Thorn supports linux-amd64 and darwin-arm64, not ${thorn.platform}`)
}

const target = mac ? "aarch64-apple-darwin" : "x86_64-unknown-linux-musl"
const release = `https://github.com/casey/just/releases/download/${version}`

export default thorn.build({
  name: "just-bin",
  version,
  source: {
    url: `${release}/just-${version}-${target}.tar.gz`,
    checksums: `${release}/SHA256SUMS`,
    strip: 0,
  },
  script: `
    mkdir -p "$out/bin" "$out/share/licenses/just"
    cp just "$out/bin/just"
    chmod 755 "$out/bin/just"
    if [ -f LICENSE ]; then cp LICENSE "$out/share/licenses/just/"; fi
  `,
})
