#!/usr/bin/env bash
# Sourced by tests/init-view.sh and tests/init-view/selftest.sh: the digest a program's scalac dumps are kept under
# (out/init-view/oracle/<program>-<digest>/), one computation for the suite and its self-test, so that the self-test
# takes this run's kept dump and never another environment's.
# init_view_digest <program directory> <environment key>: over the program's sources, its members.txt (the library
# classes whose trees both dumps print), InitDump.scala, initdump.py and the environment key
# (tests/init-view/environment.sh --key: both JDKs and the library's jar).
init_view_digest() {
  local dir=${1%/} members=
  [ -f "$dir/members.txt" ] && members=$dir/members.txt
  { cat "$dir"/*.scala ${members:+"$members"} tests/init-view/InitDump.scala tests/init-view/initdump.py; echo "$2"; } | sha256sum | cut -c1-16
}

# init_view_this_dump <work> <program> <environment key>: this run's kept dump directory of the program, printed. Exit 0
# where the suite ran the program this run (its status `ran`, which the suite writes afresh, `notrun` where it skips)
# and the dump is where the key's digest names it; 2 where the suite did not run it this run; 1 where it ran it but the
# dump is not there: a key that cannot be resolved here (another library, no coursier), which is a failure and never a
# run left out.
init_view_this_dump() {
  local dir="$1/oracle/$2-$(init_view_digest "tests/init-view/programs/$2" "$3")/"
  [ "$(cat "$1/teq/$2/status" 2> /dev/null)" = ran ] || return 2
  echo "$dir"
  [ -s "${dir}pickler.dump" ] || return 1
}
