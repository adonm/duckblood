// Pinned Debian 12 Mozilla root CA bundle for hermetic OCI container images.
const version = "20230311+deb12u1"
const snap = "https://snapshot.debian.org/archive/debian/20261218T024810Z"

const raw = thorn.unpack({
  name: "ca-certificates-raw",
  version,
  platform: "linux-amd64",
  archives: [
    {
      url: `${snap}/pool/main/c/ca-certificates/ca-certificates_${version}_all.deb`,
      sha256: "0d5f444f594e48c1e16a41d8fc628a09b24c658916a1274025c2330f2a802bed",
      prefix: "deb",
    },
  ],
})

export default thorn.build({
  name: "ca-certificates",
  version,
  env: { RAW: raw.path() },
  script: `
    mkdir -p "$out/etc/ssl/certs"
    cat "$RAW"/share/ca-certificates/mozilla/*.crt > "$out/etc/ssl/certs/ca-certificates.crt"
    test -s "$out/etc/ssl/certs/ca-certificates.crt"
  `,
})
