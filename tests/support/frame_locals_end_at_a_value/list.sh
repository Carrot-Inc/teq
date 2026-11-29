#!/usr/bin/env bash
# The offsets and counts of trailing tops in each nonempty table. The compilers place
# frames at different offsets, so only frames with an unset last local have an entry.
set -o pipefail
javap -v -p -classpath "$1" 'Main$' Counter | awk '
  function end_frame(    i) {
    if (!frame) return
    pc += delta + 1
    for (i = size; i > 0 && locals[i] == "top"; i--) {}
    if (i < size) hits = hits " " pc "/" (size - i)
    frame = 0
  }
  function end_table() {
    end_frame()
    if (table) print method " trailing tops (offset/count):" (hits == "" ? " none" : hits)
    table = 0
    hits = ""
  }
  /^  [^ ]|^}/ {
    end_table()
    method = $0
    sub(/\(.*/, "", method)
    sub(/.* /, "", method)
    take = (method ~ /^(afterJoin|nestedReturns|guarded|Counter)$/)
    split("", locals)
    pc = -1
  }
  take && /args_size=/ { size = $NF; sub(/args_size=/, "", size) }
  take && $1 == "StackMapTable:" && $NF > 0 { table = 1 }
  take && $1 == "frame_type" {
    end_frame()
    frame = 1
    kind = $3
    delta = kind % 64
    if (kind >= 248 && kind <= 250) size -= 251 - kind
    if (kind == 255) size = 0
  }
  frame && $1 == "offset_delta" { delta = $3 }
  frame && $1 == "locals" {
    entries = $0
    sub(/^.*\[ */, "", entries)
    sub(/ *\]$/, "", entries)
    if (entries != "") {
      n = split(entries, added, /, */)
      for (i = 1; i <= n; i++) locals[++size] = added[i]
    }
  }
  END { end_table() }' | LC_ALL=C sort
