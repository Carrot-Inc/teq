// node bench/app/export-build.mjs <build.json> <teq> <out dir> [<teq argument>...]: the application's export build,
// the file sbt-teq's teqExport writes, built by <teq> the way the gate's application lines build it: its
// sources, class path and flags (and the arguments after the out dir, `--threads 4` say), split into <out dir>, in
// the root the file names. Prints one line (the root, the exit code, the error
// or total line of --time) and exits with teq's code; a teq that did not end by itself (past the bound, or a signal)
// with 125, never with a code teq gives. Under EXPORT_BUILD_OUTPUT=<file> teq's whole stdout and stderr go to that
// file too, the summary keeping only the first error; under EXPORT_BUILD_DIAGNOSTICS=<file> teq writes its own account
// of the build there (`--diagnostics`: a record a diagnostic, then the outcome with its count of errors), which
// bench/app/refusals.py reads. Each file is removed before teq starts (a file that cannot be removed ends the build,
// 125), so that what is there after was written by this run; neither is ever inside the out dir, which is compared
// file by file.
import { readFileSync, mkdirSync, writeFileSync, rmSync, existsSync } from "node:fs"
import { spawnSync } from "node:child_process"
import { resolve } from "node:path"
const [file, teq, out, ...extra] = process.argv.slice(2)
const d = JSON.parse(readFileSync(file, "utf-8"))
const root = resolve(file, "..", d.root ?? "../../..")
const flags = [...(d.maxInlines ? ["--max-inlines", String(d.maxInlines)] : []), ...(d.strictEquality ? ["--strict-equality"] : []), ...(d.kindProjector ? ["--kind-projector"] : []), ...(d.language?.length ? ["--language", d.language.join(",")] : []), ...(d.werror ? ["--werror"] : []), ...(d.cacheableState ?? []).flatMap((n) => ["--cacheable-state", n])]
// The words before the compiler's verb for this binary, which may be master's or the reference's from before the
// project verbs took the top level (bench/app/export-identity.sh builds both): `compiler` when `<teq> compiler --help`
// exits 0, none under the old spelling (the usage, exit 2), probed once here before the build, as
// tests/support/compiler-words.sh and bench/pairs.py probe theirs, and gone with them when bench/reference.txt
// advances past the first release that carries the top-level verbs.
const words = spawnSync(teq, ["compiler", "--help"], { stdio: "ignore", timeout: 30000 }).status === 0 ? ["compiler"] : []
const diagnostics = process.env.EXPORT_BUILD_DIAGNOSTICS
for (const file of [process.env.EXPORT_BUILD_OUTPUT, diagnostics]) {
  if (!file) continue
  rmSync(file, { force: true })
  if (existsSync(file)) {
    console.log(`root ${root}; ${file} could not be removed before the build: no build`)
    process.exit(125)
  }
}
const args = [...words, "build", ...d.sources, "--classpath", d.classpath.join(":"), ...flags, "--split", resolve(out), "--time",
  ...(diagnostics ? ["--diagnostics", resolve(diagnostics)] : []), ...extra]
mkdirSync(out, { recursive: true })
const r = spawnSync(teq, args, { cwd: root, encoding: "utf-8", timeout: 300000, maxBuffer: 1 << 28 })
if (process.env.EXPORT_BUILD_OUTPUT) writeFileSync(process.env.EXPORT_BUILD_OUTPUT, (r.stdout ?? "") + (r.stderr ?? ""))
const ended = r.status === null ? `did not end by itself (${r.signal ?? r.error?.code ?? "no status"})` : `exit ${r.status}`
console.log(`root ${root}; ${ended}; ` + (r.stderr ?? "").split("\n").filter((l) => / error: |errors? found|total/.test(l)).slice(-2).join(" | ").slice(0, 200))
process.exit(r.status ?? 125)
