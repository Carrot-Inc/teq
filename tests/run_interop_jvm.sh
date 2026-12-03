#!/usr/bin/env bash
# Programs that reach this compiler's `@jvm` and `@js` marks and its JavaScript types on the JVM
# with no class of the mark's name in the program. scalac rejects each (the mark's type is not
# found, or the Scala.js package is absent), so each expectation is this compiler's own output:
# a .check holds the build's whole output and the source's `// exit:` its status, with the
# errors suite's `// command:`, `// teq:` and `// jars:` lines; a .expected holds what the built
# program prints.
cd "$(dirname "$0")/.." || exit 1
TEQ=${TEQ:-./target/release/teq}
. tests/support/jars.sh
. tests/support/pending.sh
out=out/interop-jvm
pending_begin interop-jvm "$out" "$@"
for src in tests/interop-jvm/*.scala; do
  name=$(basename "$src" .scala)
  jars_of "$src" jvm
  if ! jars_require "$name"; then
    echo "skip $name: not in the coursier cache:$JARS_MISSING"
    pending_skip "$name" "not in the coursier cache:$JARS_MISSING"
    continue
  fi
  read -ra flags <<< "$(sed -n 's|^// teq: ||p' "$src" | head -1)"
  [ -z "$JARS_CP" ] || flags+=(--classpath "$JARS_CP")
  actual=$out/$name.actual
  expected=${src%.scala}.check
  if [ -f "$expected" ]; then
    command=$(sed -n 's|^// command: ||p' "$src" | head -1)
    want=$(sed -n 's|^// exit: \([0-9][0-9]*\)$|\1|p' "$src" | head -1)
    want=${want:-1}
    diagnostics=$(timeout 20 "$TEQ" compiler "${command:-build}" "$src" --target jvm "${flags[@]}" -o "$out/$name.jar" 2>&1)
    code=$?
    printf '%s\n' "$diagnostics" > "$actual"
  else
    expected=${src%.scala}.expected
    want=0
    RUN_DIAGNOSTICS=$out/$name.compile run_jvm 20 "$out/$name.jar" "$JARS_CP" --build "$src" --target jvm "${flags[@]}" > "$actual"
    code=$?
  fi
  why=
  if [ "$code" -ne "$want" ]; then
    why="exit $code, expected $want"
  elif ! diff -q "$expected" "$actual" > /dev/null; then
    why="output differs from $expected"
  fi
  if [ -n "$why" ]; then
    if ! pending_listed "$name"; then
      echo "FAIL $name: $why"
      if [ "$expected" = "${src%.scala}.expected" ] && [ "$code" -ne 0 ]; then cat "$out/$name.compile"; fi
      diff "$expected" "$actual" | head -${DIFF_LINES:-10}
    fi
    pending_fail "$name" "$why"
  else
    pending_pass "$name"
  fi
done
pending_end
