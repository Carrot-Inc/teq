// tests/watch-memory/without-field.mjs, loaded with `node --import`: every read of a process's /proc/<pid>/smaps or
// smaps_rollup comes back without its lines of the field WITHOUT_FIELD names (default Anonymous), the rest as read.
// The suite's plant (tests/watch-memory.sh) holds the driver to failing by name where a field it needs is missing,
// never measuring it as zero.
import fs from "node:fs"
import { syncBuiltinESMExports } from "node:module"

const field = process.env.WITHOUT_FIELD ?? "Anonymous"
const original = fs.readFileSync
fs.readFileSync = function (path, ...args) {
  const result = original.call(this, path, ...args)
  if (/^\/proc\/\d+\/smaps(_rollup)?$/.test(String(path)) && typeof result === "string")
    return result.replace(new RegExp(`^${field}:.*\\n`, "gm"), "")
  return result
}
syncBuiltinESMExports()
