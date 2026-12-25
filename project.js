// DuckBlood developer & CI toolchain environment managed by Thorn.
// Use `thorn shell` for an interactive shell, `thorn run -- just <task>` for tasks,
// and `thorn lock` to pin exact digests in thorn.lock.
const blood = thorn.import("./thorn/blood.js")
const just = thorn.import("./thorn/just.js")
const go = thorn.import("go-bin@1.27.5")

const tools = [blood, just, go]
if (thorn.platform === "linux-amd64") {
  tools.push(thorn.import("./thorn/clang.js"))
}

export default tools
