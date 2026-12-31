// Prebuilt `crane` OCI registry CLI (google/go-containerregistry) for validating
// and pushing Thorn-built container images without Docker or a Dockerfile.
const version = "0.22.1"
const targetMap = {
  "linux-amd64": "Linux_x86_64",
  "linux-arm64": "Linux_arm64",
  "darwin-arm64": "Darwin_arm64",
}
const target = targetMap[thorn.platform]
if (!target) {
  throw new Error(
    `crane ${version} via Thorn supports linux-amd64, linux-arm64, and darwin-arm64, not ${thorn.platform}`
  )
}
const release = `https://github.com/google/go-containerregistry/releases/download/v${version}`

export default thorn.build({
  name: "crane-bin",
  version,
  source: {
    url: `${release}/go-containerregistry_${target}.tar.gz`,
    checksums: `${release}/checksums.txt`,
    strip: 0,
  },
  script: `
    mkdir -p "$out/bin" "$out/share/licenses/crane"
    cp crane "$out/bin/crane"
    chmod 755 "$out/bin/crane"
    if [ -f LICENSE ]; then cp LICENSE "$out/share/licenses/crane/"; fi
  `,
})