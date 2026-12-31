// Pinned Blood compiler binary recipe (linux-amd64, linux-arm64, and darwin-arm64).
// Uses requires: [libc] on Linux (omitting cxxruntime) because blood only links
// libc/libm/libdl/libpthread and adding cxxruntime triggers Thorn 0.3.14's ELF
// RPATH patcher to expand PT_LOAD over .bss, breaking sysroot.k2 loading.
const version = "0.0.28"
const targetMap = {
  "linux-amd64": "linux-x86_64",
  "linux-arm64": "linux-arm64",
  "darwin-arm64": "macos-arm64",
}
const target = targetMap[thorn.platform]
if (!target) {
  throw new Error(
    `blood ${version} via Thorn supports linux-amd64, linux-arm64, and darwin-arm64, not ${thorn.platform}`
  )
}
const mac = thorn.platform === "darwin-arm64"
const release = `https://github.com/anomalyco/blood/releases/download/v${version}`

export default thorn.build({
  name: "blood-bin",
  version,
  requires: mac ? [] : [thorn.import("libc")],
  source: {
    url: `${release}/blood-${version}-${target}.tar.gz`,
    checksums: `${release}/SHA256SUMS.txt`,
    strip: 0,
  },
  script: `
    mkdir -p "$out/bin" "$out/lib/blood" "$out/share/licenses/blood-bin"
    for f in blood blood-dev std-store share README.md THIRD-PARTY-NOTICES.md; do
      if [ -e "$f" ]; then cp -R "$f" "$out/lib/blood/"; fi
    done
    test -x "$out/lib/blood/blood"
    test -s "$out/lib/blood/std-store/sysroot.k2"
    cp LICENSE "$out/share/licenses/blood-bin/"
    if [ -f UNICODE-LICENSE.txt ]; then cp UNICODE-LICENSE.txt "$out/share/licenses/blood-bin/"; fi
    ln -s ../lib/blood/blood "$out/bin/blood"
    if [ -x "$out/lib/blood/blood-dev" ]; then ln -s ../lib/blood/blood-dev "$out/bin/blood-dev"; fi
  `,
})