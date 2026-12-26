// Prebuilt `blood-just` pure-Blood drop-in replacement for `just` 1.60.0
// (https://github.com/adonm/blood-just) so `project.js` stays 100% Blood-native.
const version = "v1.60.0.1"
const targetMap = {
  "linux-amd64": "linux-x86_64",
  "linux-arm64": "linux-arm64",
  "darwin-arm64": "macos-arm64",
}
const target = targetMap[thorn.platform]
if (!target) {
  throw new Error(`blood-just ${version} via Thorn supports linux-amd64, linux-arm64, and darwin-arm64, not ${thorn.platform}`)
}

const release = `https://github.com/adonm/blood-just/releases/download/${version}`

export default thorn.build({
  name: "blood-just",
  version,
  source: {
    url: `${release}/blood-just-${version}-${target}.tar.gz`,
    checksums: `${release}/SHA256SUMS.txt`,
    strip: 0,
  },
  script: `
    mkdir -p "$out/bin" "$out/share/licenses/blood-just"
    cp just "$out/bin/just"
    chmod 755 "$out/bin/just"
    ln -sf just "$out/bin/blood-just"
    if [ -f LICENSE ]; then cp LICENSE "$out/share/licenses/blood-just/"; fi
  `,
})
