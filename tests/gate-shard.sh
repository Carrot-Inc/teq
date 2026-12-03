#!/usr/bin/env bash
# One shard of tests/gate.sh, on a remote machine: the gate copies this file into out/gate/ of its mirror of the
# landing worktree and starts it there under nohup with the shard's list (one suite a line: its name, then its
# command, run from the mirror's root as tests/all.sh runs it). It takes the head's binary, and beside it builds what
# the list needs (the unit tests' build for cargo-test; for jvm-assertions the assertion-enabled build, by
# `tests/jvm-assertions.sh --build` into target/gate-checks, kept between gates as target/gate-test is, stamped with
# GATE_REVISION, its binary and output handed to the row as TEQ_CHECKS and TEQ_CHECKS_BUILD_LOG; for
# split-determinism, master's binary from the mirror
# GATE_REF names, when the gate has synced one), then runs the suites one after another, each under TEQ=the head's
# binary and a bound of GATE_SUITE_SECONDS (default 1800), its output in out/gate/<name>.log (a piece's, `lsp.1/4`, in
# out/gate/lsp.1of4.log); a suite that exits 0 but says it skipped for want of something (a line matching GATE_SKIPS
# and not GATE_ALLOWED) fails. Each step appends "<name> <exit> <seconds> <its last line>" to out/gate/status, and
# "done" ends it; the gate polls that file.
# The head's binary is built once for the gate, by the machine it names the builder (GATE_BUILD=1, or any machine
# when GATE_HEAD_DIR is unset), as the timing lines build (build_teq of tests/support/build-manifest.sh): stamped
# with the head's revision, GATE_REVISION, checked to name it, and described in out/gate/build.manifest (GATE_SOURCE
# the hash of its sources, the binary's digest), since the gate ships it to the other machines and its comparison
# machine may measure it. Elsewhere it is the builder's binary the gate mirrors to GATE_HEAD_DIR (../teq-head) and
# announces in its ready file ("<builder> <digest>") within GATE_HEAD_WAIT seconds (default 1800): used as it is
# once it has that digest, the manifest's revision and source, and runs here as a plain build of the head
# (`received`); built here instead when the gate writes build-here there (the builder's build failed) or the
# shipped binary fails a check, which the build step says. Where the list holds a native suite (native-build, idna,
# native-fetch), the pinned zig is then fetched into target/cross unless the tree holds it (the step `zig`).
# Its marker, the REMOTE_RUN the remote agent's run.sh exports to the command that started it and so to every process
# of the shard, goes to out/gate/remote-run at its start: a gate stopped by a signal ends by it what the shard's runner
# started (tests/gate.sh's `finish`, stop_scan).
cd "$(dirname "$0")/../.."
list=$1
gate=out/gate
status=$gate/status
echo "${REMOTE_RUN:-}" > $gate/remote-run
export TEQ=$PWD/target/release/teq
now() { date +%s; }
# step <name> <exit> <started> <log>
step() {
  printf '%s %s %s %s\n' "$1" "$2" $(($(now) - $3)) "$(grep -v '^[[:space:]]*$' "$4" 2> /dev/null | tail -1 | tr -d '\r' | tr '\t' ' ' | cut -c1-300)" >> $status
}
started=$(now)
if grep -q '^cargo-test ' "$list"; then
  CARGO_TARGET_DIR=target/gate-test cargo test --release --no-run > $gate/cargo-test.build.log 2>&1 &
  test_build=$!
fi
if grep -q '^jvm-assertions ' "$list"; then
  TEQ_REVISION=$GATE_REVISION bash tests/jvm-assertions.sh --build target/gate-checks > $gate/jvm-assertions.build.log 2>&1 &
  checks_build=$!
fi
if [ -n "$GATE_REF" ] && grep -q '^split-determinism ' "$list"; then
  (cd "$GATE_REF" && cargo build --release) > $gate/ref.build.log 2>&1 &
  ref_build=$!
fi
. tests/support/build-manifest.sh
build_here() {
  build_teq . "$GATE_REVISION" >> $gate/build.log 2>&1 && manifest . "$GATE_REVISION" > $gate/build.manifest 2>> $gate/build.log &&
    of_sources $gate/build.manifest "$GATE_SOURCE" >> $gate/build.log
}
: > $gate/build.log
if [ -n "$GATE_HEAD_DIR" ] && [ "$GATE_BUILD" != 1 ]; then
  for i in $(seq 1 $(( ${GATE_HEAD_WAIT:-1800} / 5 ))); do
    [ -e "$GATE_HEAD_DIR/ready" ] || [ -e "$GATE_HEAD_DIR/build-here" ] && break
    sleep 5
  done
  if [ -e "$GATE_HEAD_DIR/ready" ]; then
    read -r from digest < "$GATE_HEAD_DIR/ready"
    # the head's binary is a build of GATE_HEAD_REVISION: the head's commit, or the revision of the same sources the
    # gate's kept build names (tests/gate.sh proved its sources the head's)
    if why=$(received "$GATE_HEAD_DIR" "${GATE_HEAD_REVISION:-$GATE_REVISION}" "$GATE_SOURCE" "$digest"); then
      export TEQ=$(cd "$GATE_HEAD_DIR" && pwd)/teq
      cp "$GATE_HEAD_DIR/manifest" $gate/build.manifest
      echo "the head's binary from $from after $(($(now) - started))s$(h=${GATE_HEAD_REVISION:-$GATE_REVISION}; [[ $h == "$GATE_REVISION"* || $GATE_REVISION == "$h"* ]] || echo ", built from $h of the same sources"), its digest $digest, glibc here $(ldd --version 2>&1 | head -1 | awk '{print $NF}')" >> $gate/build.log
      code=0
    else
      build_here
      code=$?
      echo "$([ $code = 0 ] && echo built || echo "the build failed") here, the head's binary from $from refused: $why" >> $gate/build.log
    fi
  elif [ -e "$GATE_HEAD_DIR/build-here" ]; then
    build_here
    code=$?
    echo "$([ $code = 0 ] && echo built || echo "the build failed") here: $(cat "$GATE_HEAD_DIR/build-here")" >> $gate/build.log
  else
    echo "no head's binary after ${GATE_HEAD_WAIT:-1800}s" >> $gate/build.log
    code=1
  fi
else
  build_here
  code=$?
fi
step build $code $started $gate/build.log
if [ $code != 0 ]; then
  echo done >> $status
  exit 1
fi
# The native suites' zig: the pinned one, fetched into target/cross by bench/zig.sh's fetch, by its digest, when the
# tree lacks it (nothing fetched when it holds it), where those suites find it; so that no machine's state decides
# their lines. A failed fetch is a step of its own, failed, and the suites then fail on their skip lines.
if grep -qE '^(native-build|idna|native-fetch)([. ]|$)' "$list"; then
  started=$(now)
  bash -c '. bench/zig.sh && zig_fetch && echo "zig $("$zig" version) at $zig"' > $gate/zig.log 2>&1
  step zig $? $started $gate/zig.log
fi
while read -r name cmd; do
  [ -n "$name" ] || continue
  started=$(now)
  log=$gate/${name//\//of}.log
  # a run over named programs alone (tests/support/cases.sh's TEQ_CASES, TEQ_ERRORS) is never a gate's line
  if [ -n "${TEQ_CASES:-}${TEQ_ERRORS:-}" ]; then
    echo "FAIL: a filter of the programs is set in this machine's environment (${TEQ_CASES:+TEQ_CASES=$TEQ_CASES }${TEQ_ERRORS:+TEQ_ERRORS=$TEQ_ERRORS}): a gate's line runs its suite whole" > $log
    step $name 1 $started $log
    continue
  fi
  if [ "$name" = cargo-test ] && ! wait $test_build; then
    cp $gate/cargo-test.build.log $log
    step $name 1 $started $log
    continue
  fi
  if [ "$name" = jvm-assertions ]; then
    if [ -n "${JVM_ASSERTIONS_CASES+set}" ]; then
      echo "FAIL jvm-assertions: JVM_ASSERTIONS_CASES is set in the shard's environment (\"$JVM_ASSERTIONS_CASES\"): a gate builds the whole corpus" > $log
      step $name 1 $started $log
      continue
    fi
    if ! wait $checks_build; then
      { tail -20 $gate/jvm-assertions.build.log; echo "FAIL jvm-assertions: the assertion-enabled build failed"; } > $log
      step $name 1 $started $log
      continue
    fi
    export TEQ_CHECKS=$PWD/$(sed -n 's/^jvm-assertions: built \(.*\) in [0-9]* s$/\1/p' $gate/jvm-assertions.build.log)
    export TEQ_CHECKS_BUILD_LOG=$PWD/$gate/jvm-assertions.build.log
  fi
  if [ "$name" = split-determinism ] && [ -n "$ref_build" ]; then
    if ! wait $ref_build; then
      { tail -20 $gate/ref.build.log; echo "FAIL: master's build for REF in $GATE_REF"; } > $log
      step $name 1 $started $log
      continue
    fi
    export REF=$(cd "$GATE_REF" && pwd)/target/release/teq
  fi
  timeout -k 10 "${GATE_SUITE_SECONDS:-1800}" bash -c "$cmd" > $log 2>&1 < /dev/null
  code=$?
  lack=$(grep -E "$GATE_SKIPS" $log | grep -v -E "$GATE_ALLOWED" | head -1)
  if [ $code = 0 ] && [ -n "$GATE_SKIPS" ] && [ -n "$lack" ]; then
    echo "gate: a skip for want of what the machine should hold: $lack" >> $log
    code=1
  fi
  step $name $code $started $log
done < "$list"
echo done >> $status
