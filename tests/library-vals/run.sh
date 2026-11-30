#!/usr/bin/env bash
# Run the corpus against its pending list. --capture records both scalac targets.
# --relist CASE/LEG ... accepts exactly those differences. --self-test runs the plants.
# A listed line binds this compiler's observation by digest (observe.py fingerprint). A failed compile's stderr
# also prints teq's own timings: of it the digest takes only the rendered error lines, never the whole stream.
# The digest also leaves out what the engine's or the JDK's version decides and the program does not (node's own
# frames, a JDK module's frames), and every compilation reads JDK release 17's API (--release 17, corpus.JDK_RELEASE),
# which every JDK from 18 on holds: the records are one on the pool's node 25 / JDK 24 and the hosted node 22 / JDK 21.
# Beyond the tree it reads the jars tests/support/jars.sh names (scala-library, scala3-library, the Scala.js class path)
# and scala-cli, whose own compiler for -S 3.8.4 the tool fetches itself.
set -eu
cd "$(dirname "$0")/../.."
export PYTHONDONTWRITEBYTECODE=1
mkdir -p out/library-vals/tmp
export TMPDIR=$PWD/out/library-vals/tmp
export TEQ_CACHE_DIR=${TEQ_CACHE_DIR:-$PWD/out/library-vals/cache}
export TEQ_THREADS=${TEQ_THREADS:-1}
exec python3 tests/library-vals/run.py "$@"
