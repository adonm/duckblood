// Linux x86-64 prebuilt Clang 19 + LLD 19 toolchain unpacked from pinned Debian 12
// snapshot packages (zero source builds), pinned to Thorn's glibc 2.36 sysroot so
// every linked binary is portable across modern Linux distros and runs cleanly in
// thorn/oci-base.js containers without host glibc leakage.
if (thorn.platform !== "linux-amd64") {
  throw new Error(`thorn/clang.js is linux-amd64 only (got ${thorn.platform})`)
}

const version = "20261218T024810Z"
const snap = `https://snapshot.debian.org/archive/debian/${version}`
const gcc = thorn.import("gcc-bootstrap")
const libc = thorn.import("libc")
const cxxruntime = thorn.import("cxxruntime")

const raw = thorn.unpack({
  name: "duckblood-clang-raw",
  version,
  sysroot: true,
  requires: [gcc, libc, cxxruntime],
  archives: [
    { url: `${snap}/pool/main/l/llvm-toolchain-19/clang-19_19.1.7-3~deb12u1_amd64.deb`, sha256: "89ab931a9bbfd567a76df3141af5d5ec67b01d800150e614f2c9bf4671da9b08", prefix: "deb" },
    { url: `${snap}/pool/main/l/llvm-toolchain-19/libclang-common-19-dev_19.1.7-3~deb12u1_amd64.deb`, sha256: "811c2d398ad772204ec05ffde485cbbc4c210abc5dcf0068ff9ca3e647591ce7", prefix: "deb" },
    { url: `${snap}/pool/main/l/llvm-toolchain-19/libclang-cpp19_19.1.7-3~deb12u1_amd64.deb`, sha256: "5daa784e1d747db320c16604729ffa805e6bfd72d3ac0b7cb0ee5f1a7ebc8aae", prefix: "deb" },
    { url: `${snap}/pool/main/l/llvm-toolchain-19/libllvm19_19.1.7-3~deb12u1_amd64.deb`, sha256: "6edf3a8b28495cdba883d9760e0dca1a81983fc497a5f989dc64d0d96d23b4aa", prefix: "deb" },
    { url: `${snap}/pool/main/l/llvm-toolchain-19/lld-19_19.1.7-3~deb12u1_amd64.deb`, sha256: "416e084363a16a7060eaa6343ed641dfe864b8208c39170ee00a5679e4b486a2", prefix: "deb" },
    { url: `${snap}/pool/main/l/llvm-toolchain-19/libclang1-19_19.1.7-3~deb12u1_amd64.deb`, sha256: "0e5cf7d98563ef2c74339d608b219a2b113e7c91c2834dabaeee423ce3bf2f96", prefix: "deb" },
    { url: `${snap}/pool/main/z/z3/libz3-4_4.8.12-3.1_amd64.deb`, sha256: "6221ca25ad5abcfbe1965801029d85a88b4775320384b4b716de8fab7a4d2f7a", prefix: "deb" },
    { url: `${snap}/pool/main/libx/libxml2/libxml2_2.9.14+dfsg-1.3~deb12u6_amd64.deb`, sha256: "4460e39dda10a815881374217cde08474747cfa018358cd8612c14b390eff53b", prefix: "deb" },
    { url: `${snap}/pool/main/i/icu/libicu72_72.1-3+deb12u1_amd64.deb`, sha256: "f7f6f99c6d7b025914df2447fc93e11d22c44c0c8bdd8b6f36691c9e7ddcef88", prefix: "deb" },
    { url: `${snap}/pool/main/libe/libedit/libedit2_3.1-20221030-2_amd64.deb`, sha256: "1cf14abf2716d3279db12d0657a5737cf70074a1e71d3bdf73206625e3c89ce6", prefix: "deb" },
    { url: `${snap}/pool/main/libb/libbsd/libbsd0_0.11.7-2_amd64.deb`, sha256: "bb31cc8b40f962a85b2cec970f7f79cc704a1ae4bad24257a822055404b2c60b", prefix: "deb" },
    { url: `${snap}/pool/main/libm/libmd/libmd0_1.0.4-2_amd64.deb`, sha256: "03539fd30c509e27101d13a56e52eda9062bdf1aefe337c07ab56def25a13eab", prefix: "deb" },
    { url: `${snap}/pool/main/libf/libffi/libffi8_3.4.4-1_amd64.deb`, sha256: "6d9f6c25c30efccce6d4bceaa48ea86c329a3432abb360a141f76ac223a4c34a", prefix: "deb" },
    { url: `${snap}/pool/main/n/ncurses/libtinfo6_6.4-4_amd64.deb`, sha256: "072d908f38f51090ca28ca5afa3b46b2957dc61fe35094c0b851426859a49a51", prefix: "deb" },
    { url: `${snap}/pool/main/x/xz-utils/liblzma5_5.4.1-1+deb12u1_amd64.deb`, sha256: "f96d8876b53ec89d76a992bc199679b818cf518225a768954d9451fb556a4eb7", prefix: "deb" },
  ],
})

export default thorn.build({
  name: "duckblood-clang",
  version,
  requires: [raw, gcc, libc, cxxruntime],
  env: {
    RAW: raw.path(),
    GCC: gcc.path(),
    LIBC: libc.path(),
    CXX: cxxruntime.path(),
  },
  script: `
    mkdir -p "$out/bin" "$out/sysroot/lib64" "$out/sysroot/usr/lib/x86_64-linux-gnu"
    ln -s "$LIBC/lib" "$out/sysroot/lib"
    ln -s ../lib/x86_64-linux-gnu/ld-linux-x86-64.so.2 "$out/sysroot/lib64/ld-linux-x86-64.so.2"
    ln -s "$LIBC/include" "$out/sysroot/usr/include"
    ln -s "$LIBC/lib/x86_64-linux-gnu"/* "$out/sysroot/usr/lib/x86_64-linux-gnu/"
    if [ -e "$CXX/lib/x86_64-linux-gnu/libgcc_s.so.1" ]; then
      ln -sf "$CXX/lib/x86_64-linux-gnu/libgcc_s.so.1" "$out/sysroot/usr/lib/x86_64-linux-gnu/libgcc_s.so.1"
    fi
    ln -s "$GCC/lib/gcc" "$out/sysroot/usr/lib/gcc"

    LIBDIR="$RAW/lib/x86_64-linux-gnu:$GCC/lib/x86_64-linux-gnu:$CXX/lib/x86_64-linux-gnu"

    write_cc_wrapper() {
      name="$1"
      target="$2"
      printf '#!/bin/sh\nexport LD_LIBRARY_PATH="%s\${LD_LIBRARY_PATH:+:\$LD_LIBRARY_PATH}"\nexec "%s" --sysroot="%s/sysroot" --gcc-toolchain="%s/sysroot/usr" -B"%s/bin" -B"%s/bin" "\$@"\n' \
        "$LIBDIR" "$target" "$out" "$out" "$out" "$GCC" > "$out/bin/$name"
      chmod 755 "$out/bin/$name"
    }

    write_ld_wrapper() {
      name="$1"
      target="$2"
      printf '#!/bin/sh\nexport LD_LIBRARY_PATH="%s\${LD_LIBRARY_PATH:+:\$LD_LIBRARY_PATH}"\nexec "%s" "\$@"\n' \
        "$LIBDIR" "$target" > "$out/bin/$name"
      chmod 755 "$out/bin/$name"
    }

    write_cc_wrapper clang "$RAW/bin/clang-19"
    write_cc_wrapper clang-19 "$RAW/bin/clang-19"
    write_cc_wrapper clang++ "$RAW/bin/clang++-19"
    write_cc_wrapper clang++-19 "$RAW/bin/clang++-19"
    write_ld_wrapper ld.lld "$RAW/bin/ld.lld-19"
    write_ld_wrapper ld.lld-19 "$RAW/bin/ld.lld-19"
    write_ld_wrapper lld "$RAW/bin/lld-19"
    write_ld_wrapper lld-19 "$RAW/bin/lld-19"
  `,
})
