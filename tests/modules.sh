#!/usr/bin/env bash
# The module harness: programs of tests/modules split
# into modules a, b and, for a diamond, c (b depends on a, c on a and b), each built in the
# product mode (`--products`) as one program (whole) and module by module against the
# upstream products (split). Every JVM build links against scala-library's jar, pinned on its
# class path, and every java run has the jar beside the classes. Per case:
#   classes  every class file and .tasty a module's products own is byte-identical between the
#            split and the whole build (the std classes the manifest marks are left out);
#   diags    a case with expect-errors.txt has b fail with the same diagnostics whole and split,
#            and those diagnostics are the file's;
#   manifest every product has its owning source, one of the module's, and a .tasty that one
#            of its class files names in a TASTY attribute; every class file has the Scala
#            marker (the manifest's contract, apart from how the classes were emitted);
#   subset   every module's sources built as one module into its own directory (on its class
#            path), then each module's sources rebuilt alone into a copy of it: the directory the
#            whole build's, files and manifest byte for byte, and with run.txt it runs as the
#            whole program; in a case with subset-workers.txt (`<workers> <seeds>`) each module's
#            sources also rebuilt at that many workers under each seed of the schedule's shaker
#            (`TEQ_SHAKE`, src/shake.rs), the directory the whole build's each time, and the line
#            `subset-workers` says how many of those rebuilds a wait under the loader's lock gave
#            to one worker; then the last module's sources removed by the manifest-only operation
#            (`--removed`), the directory a whole build's of the other sources (docs/TARGETS.md,
#            "The contract between the plugin and the compiler"); and, once per run, the own
#            directory named twice on the class path read once (`own-twice`), a definition
#            moved to another source keeping its products (`own-moved`), a publication killed
#            after its files undone by the next build that reads the directory (`own-cut`), and a class
#            a quote declares that two sources expand kept through each source's build alone, through
#            the removal of, and the edit that stops the expansion in, the source that holds it, and
#            through the earlier source added after the later one was built alone, its directory and
#            the runtime classes it needs a clean build's byte for byte, a scalac-compiled consumer of
#            the other source running over it, and so over a directory written before the module recorded
#            such uses (`own-shared`); a quote's copy's uncalled member whose signature names a type of
#            `scala.quoted` written in the split and the whole products, which a later caller invokes
#            (`quoted-member`, which no list waives);
#   routes   (a case with inline-routes.txt) the last module's inline calls of its upstreams' inline methods, built
#            split on the JVM, take the routes the file's line gives, `substituted <n> fell back <m>`
#            (tests/support/inline-routes.sh, whose header says which routes products can reach);
#   members  (a case with members.txt) each line `<module> <class> <member>...` names a class the module's
#            products must hold whole: the class, a regular expression over a class file's path without
#            `.class`, matches exactly one class file of the module's split products and one of the whole
#            build's, each owned by one of the module's sources (not one of the std classes the manifest
#            marks), each declaring every member, a name and its JVM descriptor (`dead(I)I`). It reads the
#            class files themselves, so that no exemption of the classes check (a SourceFile, a line number)
#            can hide a missing member, and neither list below waives it; a line `<module> !<class>` says
#            that the module's split products hold no class the expression matches, and the whole build's
#            none that the module's sources own or that is std;
#   check    the Scala.js module's check build over the same std (`teq compiler check --products
#            --std=scala-library`) writes the same .tasty as the JVM build;
#   check-lean  the Scala.js module's check build over teq's lean std, what a Scala.js module
#            ships: it builds, its manifest holds, and a .tasty it writes otherwise than the
#            check build over scala-library (the std's bindings differ: `Functor[List]`) has
#            scalac type the downstream modules against these pickles too; a downstream
#            whose check build fails with js-errors.txt's diagnostics (a macro reaching a
#            withheld body) fails as it must and has no lean products;
#   positions  (a case with positions.txt) the trees it lists, in its order, hold the spans it
#            gives them (scalac 3.8.4's) in the whole lean check build's pickles;
#   check-lean-whole  the lean check build of every module at once writes the pickles the
#            split lean check builds own, byte for byte;
#   run      a case with a `main` module builds it as a plain JVM program over the upstream
#            products and whole over every module's sources, and runs both: each prints the
#            case's run.txt;
#   scalac   scalac 3.8.4 types b (and c) against the upstream products directories
#            (`scala-cli compile -S 3.8.4 --classpath <dirs>`, -Werror), which is the writer's
#            validity oracle; a case whose b misuses a's API is refused there too, by scalac's own
#            errors (a timeout, a signal or a scala-cli that never reached scalac fails the check);
#   readtasty scalac 3.8.4 reads every module's pickles as its own compilation units
#            (`-from-tasty`, tests/tasty/fromtasty/Gate.scala, all of them in one JVM): every
#            right-hand side forced and the tree checker run after readTasty (-Ycheck:all), the
#            upstream modules' products on the class path.
# A case with whole.txt beside run.txt declares that its whole build prints ANOTHER output than its split one
# (whole.txt) and that both are the reference's: a statement that names an upstream module's object is judged by
# the class as the build reads it, its source in the whole build and its pickle over the products, as scalac's
# build of the sources together and its build over a jar differ. For such a case the whole build's runs are
# held to whole.txt and the split build's to run.txt (jvm-run, js-run, interp-run, the interpreter's warnings
# apart); scalac's own two builds print the same two (scalac-whole: the modules' sources together; scalac-apart:
# each module over scalac's build of the ones before); the checks that hold the split products equal to the
# whole build's are left out and said so (`left out <case> classes|subset|bundle: whole.txt`); and scalac
# compiles without -Werror (`left out <case> scalac's -Werror: whole.txt`): the statement such a case is about
# is one the reference warns of and removes.
# A case with run.txt has an entry point in its last module, or in `main` over all of them,
# and each such case is checked by:
#   jvm-run  the downstream built as a plain JVM program over the upstream products and whole
#            over every module's sources, both run with java and scala-library's jar;
#   js-run   the downstream built for JavaScript over the upstream modules' Scala.js products
#            (`check --products`, the lean std) and whole, both run with node: each prints the
#            case's run.js.txt, else its run.txt (Scala.js's output where it is not the JVM's);
#            a case with js-errors.txt has its products build fail with those diagnostics,
#            and where they name a withheld body the interpreter's run over the products stops
#            there, printing nothing;
#   interp-run  the downstream in the interpreter over the same products and whole, the same
#            output and exit, which is run.txt's or run.js.txt's (a case without js-errors.txt;
#            the split programs too, against their .expected); the interpreter builds and runs
#            in one process, so a build's summary of unreported warnings is read apart from the
#            program's lines (the whole build has the upstream's, the products build has not);
#   calls    the split JVM client's invocations into upstream classes match calls.txt, when present;
#   bundle   the two JavaScript builds byte-identical, as one file and split, in the development
#            and the release output, and under each line of bundle-flags.txt; no string of
#            absent.txt in either;
#   scalac-run  scalac 3.8.4 compiles the downstream over teq's products of the upstream, and
#            its classes run with java over teq's class files and scala-library: run.txt.
#   over-scalac  (a case with over-scalac.txt) the modules the file names built by scalac
#            3.8.4, each over the ones before it, and the others by teq in the product mode over
#            those: teq types a downstream against scalac's pickles and writes its own; with
#            run.txt the last module's classes run with java over the others': run.txt.
#   over-scalac-js  (a case with over-scalac-js.txt besides) the last module built by teq for
#            JavaScript, one file and split, and run in the interpreter, over the upstream
#            modules scalac built: their bodies read from scalac's pickles; each prints run.txt.
#   over-scalac-lean  (the same cases) the last module's lean check build (`check --products`)
#            over those upstream modules, its pickles read by scalac 3.8.4 for Scala.js
#            (`readjs` of tests/tasty/fromtasty/Gate.scala): what the lean std binds keeps the
#            upstream declaration's names in a selection's signature.
#   over-scalac-errors  (a case with expect-errors.txt, over-scalac.txt and over-scalac-errors.txt) the
#            over-scalac leg's builds, the last module by teq failing with the diagnostics of
#            over-scalac-errors.txt: a refusal held over scalac's classes as over teq's.
#   scalac-client  (a case with client/ and client.txt) scalac 3.8.4 compiles client/ over
#            every module's products, teq's (their views; `scalac-client-teq`), and over the
#            modules scalac built in the over-scalac leg (`scalac-client-scalac`, a case with
#            over-scalac.txt), and its classes run with java over those class files: client.txt
#            each time; and the client scalac compiled over scalac's modules runs over teq's
#            class files of them (`scalac-client-cross`): a module scalac compiled independently
#            links against teq's output, which a client compiled over teq's pickles, which state
#            teq's signatures, cannot tell. A client may use what teq's own downstream builds cannot type, as a
#            module scalac compiles does.
# Every case is checked by:
#   keys     the keys and tokens every product records are the whole build's, and no token is
#            two keys' (else its bundle leg is deferred as ineligible);
#   inits    what a JavaScript build over the case's Scala.js products derives from their bodies
#            (`TEQ_PRODUCT_INITS`) is each manifest's `inits`, the Scala.js and the JVM one.
# Every build of a case takes the case's directory as --sourceroot, or under
# sourceroots.txt `module` its module's.
# A check listed in tests/modules/deferred.txt (`<case> <check>  <reason>`) is one this stage
# leaves to a later one: run and reported, not counted as passed or failed.
# A check listed in tests/modules/known.txt (`<case> <check>  <reason>`) is a known departure:
# it is run and reported, and does not fail the suite. Both lists are held as tests/pending's are: a listed check
# that passes fails the run until --update takes its line out, in the same run; a check off the lists fails as any
# other. A case's verdict on the board is one outcome: a failure of a check off the lists, then a failure of a
# listed one (`fail`, its line and reason: tests/support/pending.sh pending_known), then a check not run (a
# bundle leg deferred as ineligible, the scalac checks without scala-cli: `cannot run`), then a pass. Without scala-cli the scalac checks are
# not made, which fails the suite as incomplete validation. tests/modules.sh <case>... runs only
# those cases. The cases run JOBS at a time (by default the machine's processors), each in a process of its own,
# their lines in the cases' order, the same as one at a time; the checks once per run, the split programs and the
# reads of the pickles after them. MODULES_OUT=<dir>
# keeps every build's products there, for comparing the products of two binaries. `--piece <k>/<n>` runs piece k of
# n alone (tests/support/pieces.sh): a unit is a case, one of the checks made once per run or one of the split
# programs.
# The cases expected to fail are tests/pending/modules.txt (tests/support/pending.sh; --update and --add as it
# takes them): a case fails when one of its checks does, the suite fails when a listed case passes and when an
# unlisted one fails, and a listed case's failures are neither printed nor counted.
cd "$(dirname "$0")/.."
root=$PWD
pending_args=()
plain_args=()
for arg in "$@"; do
  case $arg in --update | --add) pending_args+=("$arg") ;; *) plain_args+=("$arg") ;; esac
done
# --update takes the lines of known.txt and deferred.txt whose checks pass now out, as it takes tests/pending's (a
# case's worker, tests/modules.sh --worker, takes the run's word from its environment)
if [ "${1:-}" != --worker ]; then
  unset MODULES_LISTS_UPDATE
  for arg in "${pending_args[@]}"; do [ "$arg" != --update ] || export MODULES_LISTS_UPDATE=1; done
fi
set -- "${plain_args[@]}"
. tests/support/pieces.sh
suite_units() {
  for d in tests/modules/*/; do basename "$d"; done
  printf '%s\n' own-twice own-moved own-cut own-shared quoted-member
  awk '$1 != "" && $1 !~ /^#/ { print "split-" $1 }' tests/modules/split-programs.txt
}
worker=
if [ "$1" = --worker ]; then
  out=$2 worker=$3
  shift 3
elif pieces_option modules "$1" "$2"; then
  shift 2
  [ $# = 0 ] || { echo "modules: a piece runs the cases of its units, not cases named" >&2; exit 2; }
else
  pieces_refuse modules "$@"
fi
. tests/support/jars.sh
SL=$M2/org/scala-lang/scala-library/3.8.4/scala-library-3.8.4.jar
if [ ! -f "$SL" ]; then
  echo "modules: scala-library 3.8.4 is not in the coursier cache, which every JVM build links against"
  exit 1
fi
teq=${TEQ:-./target/release/teq}
case $teq in /*) ;; *) teq=$root/$teq ;; esac
if [ -n "$worker" ]; then
  :
elif [ -n "$MODULES_OUT" ]; then
  out=$MODULES_OUT
  case $out in /*) ;; *) out=$root/$out ;; esac
  rm -rf "$out" && mkdir -p "$out"
else
  out=$(mktemp -d "${TMPDIR:-/tmp}/teq-modules.XXXXXX")
  trap 'rm -rf "$out"' EXIT
fi
known=tests/modules/known.txt
deferred=tests/modules/deferred.txt
pass=0
fail=0
known_count=0
deferred_count=0
skipped=0
stale=0
not_run=0
scalac_ok=0
scalac_refused=0
have_scalac=1
command -v scala-cli > /dev/null 2>&1 || have_scalac=0
have_java=1
command -v java > /dev/null 2>&1 || have_java=0
have_node=1
command -v node > /dev/null 2>&1 || have_node=0

is_known() { [ -f "$known" ] && grep -q "^$1 $2 " "$known"; }
is_deferred() { [ -f "$deferred" ] && grep -q "^$1 $2 " "$deferred"; }
# listed_passes <case> <check> <list>: a check listed in known.txt or deferred.txt passed. Under --update its line
# goes (out/results/lists-off.txt, taken out of the list after the cases) and it is a pass; else the run fails on it
# (`stale`, counted apart from the case's own failures: the case's checks hold, its list does not).
listed_passes() {
  if [ -n "${MODULES_LISTS_UPDATE:-}" ]; then
    pass=$((pass + 1))
    echo "$1 $2 passes now: taken off $3"
    printf '%s %s %s\n' "$3" "$1" "$2" >> "$out/results/lists-off.txt"
  else
    stale=$((stale + 1))
    echo "FAIL $1 $2: listed in $3 and passes now (take it off: --update)"
  fi
}
result() {
  local name=$1 check=$2 ok=$3 detail=$4
  # What a class must declare is never a known departure: a waived member is a missing one.
  if [ "$check" = members ] && { is_known "$name" "$check" || is_deferred "$name" "$check"; }; then
    fail=$((fail + 1))
    echo "FAIL $name members: listed in $known or $deferred, which do not waive it"
    return
  fi
  if is_deferred "$name" "$check"; then
    if [ "$ok" = 1 ]; then listed_passes "$name" "$check" "$deferred"; return; fi
    deferred_count=$((deferred_count + 1))
    echo "deferred $name $check"
    [ -z "$detail" ] || printf '  %s\n' "$(printf '%s\n' "$detail" | grep -m1 .)"
    return
  fi
  if [ "$ok" = 1 ]; then
    if is_known "$name" "$check"; then listed_passes "$name" "$check" "$known"; return; fi
    pass=$((pass + 1))
  elif is_known "$name" "$check"; then
    known_count=$((known_count + 1))
    echo "known $name $check"
    [ -z "$detail" ] || printf '  %s\n' "$(printf '%s\n' "$detail" | grep -m1 .)"
  else
    fail=$((fail + 1))
    echo "FAIL $name $check"
    [ -n "$detail" ] && printf '%s\n' "$detail" | head -30
  fi
}

# listed_failure <case> <out>: the first listed check of the case that failed, `known <check>: <reason>` or
# `deferred <check>: <reason>`, its reason the list's.
listed_failure() {
  local kind check list
  read -r kind _ check < <(grep -m1 -E "^(known|deferred) $1 [^ ]+\$" "$2")
  [ "$kind" = known ] && list=$known || list=$deferred
  echo "$kind $check: $(grep -m1 "^$1 $check " "$list" | sed 's/^[^ ]* [^ ]* *//')"
}

# The sources of a module, sorted.
sources() { find "$1" -name '*.scala' | LC_ALL=C sort; }
# A source's path from the root: relative ones joined to it, a generated case's absolute ones as they are.
at_root() { case $1 in /*) echo "$1" ;; *) echo "$root/$1" ;; esac; }

# The --sourceroot of a module's builds: the case's directory, or the module's own.
sroot() {
  if [ "$(cat "$dir/sourceroots.txt" 2> /dev/null)" = module ]; then echo "$dir/$1"; else echo "$dir"; fi
}

# Whether two pickles are the same apart from what a Scala.js check build records of its
# expansions alone (TeqOrigins kind 8's leaves and leaf tests): every byte
# but the UUID's and the origins section's, which is the last, and the origins as listed.
same_pickle() {
  cmp -s "$1" "$2" && return 0
  python3 - "$1" "$2" <<'PYEOF' || return 1
import sys
def parts(path):
    b = open(path, 'rb').read()
    pos = 4
    def nat():
        nonlocal pos
        x = 0
        while True:
            c = b[pos]; pos += 1
            x = (x << 7) | (c & 0x7f)
            if c & 0x80:
                return x
    nat(); nat(); nat()
    n = nat(); pos += n
    header = b[:pos]
    pos += 16
    n = nat(); names = b[pos:pos + n]; pos += n
    sections = []
    while pos < len(b):
        name = nat(); n = nat(); sections.append((name, b[pos:pos + n])); pos += n
    return header, names, sections[:-1]
sys.exit(0 if parts(sys.argv[1]) == parts(sys.argv[2]) else 1)
PYEOF
  [ "$(origins_listing "$1")" = "$(origins_listing "$2")" ]
}
origins_listing() { "$teq" tasty --trees "$1" 2> /dev/null | sed -n '/^TeqOrigins:/,$p' | sed -E 's/, leaves \[[0-9, ]*\]//; s/, leaf tests \[[0-9, ]*\]//'; }

# A TASTy file's key and token, as its TeqOrigins section records them.
origin_of() { "$teq" tasty --trees "$1" 2> /dev/null | grep -m1 '^TeqOrigins:' | sed 's/^TeqOrigins: version [0-9]*, //'; }

# The class a downstream's entry point is: `p.run` for `@main def run`, `p.Use` for an object
# with a main method.
main_class() {
  python3 - "$@" <<'PYEOF'
import re, sys
for path in sys.argv[1:]:
    text = open(path).read()
    pkg = re.search(r'^package (\S+)', text, re.M)
    prefix = pkg.group(1) + '.' if pkg else ''
    m = re.search(r'@main def (\w+)', text)
    if m:
        print(prefix + m.group(1))
        break
    at = text.find('def main(')
    if at >= 0:
        objects = re.findall(r'^\s*object (\w+)', text[:at], re.M)
        if objects:
            print(prefix + objects[-1])
            break
PYEOF
}

# The files a module's products own: the manifest's class files and .tasty files.
owned() {
  python3 - "$1/teq-products.json" <<'EOF'
import json, sys
m = json.load(open(sys.argv[1]))
for p in m["products"]:
    if p.get("tasty"):
        print(p["tasty"])
    for c in p["classes"]:
        print(c)
EOF
}

# The manifest's contract, apart from how the class files were emitted: every product has the
# owning source, one of the module's; a product's .tasty is there and one of its class files
# carries its UUID in a TASTY attribute; every class file of the products has the Scala marker.
manifest_check() {
  python3 - "$1" "$2" <<'EOF'
import json, os, struct, sys
out, srcs = sys.argv[1], set(sys.argv[2].split("\n"))
m = json.load(open(os.path.join(out, "teq-products.json")))

def attributes(path):
    b = open(path, "rb").read()
    count = struct.unpack(">H", b[8:10])[0]
    pool, at, i = [None] * count, 10, 1
    while i < count:
        tag = b[at]
        at += 1
        if tag == 1:
            n = struct.unpack(">H", b[at:at + 2])[0]
            pool[i] = b[at + 2:at + 2 + n].decode("utf-8", "replace")
            at += 2 + n
        elif tag in (3, 4, 9, 10, 11, 12, 17, 18):
            at += 4
        elif tag in (5, 6):
            at += 8
            i += 1
        elif tag in (7, 8, 16, 19, 20):
            at += 2
        elif tag == 15:
            at += 3
        i += 1
    at += 6
    at += 2 + 2 * struct.unpack(">H", b[at:at + 2])[0]
    for _ in range(2):
        members = struct.unpack(">H", b[at:at + 2])[0]
        at += 2
        for _ in range(members):
            at += 6
            n = struct.unpack(">H", b[at:at + 2])[0]
            at += 2
            for _ in range(n):
                at += 6 + struct.unpack(">I", b[at + 2:at + 6])[0]
    out = {}
    for _ in range(struct.unpack(">H", b[at:at + 2])[0]):
        name, size = struct.unpack(">HI", b[at + 2:at + 8])
        out[pool[name]] = b[at + 8:at + 8 + size]
        at += 6 + size
    return out

def uuid(path):
    b = open(path, "rb").read()
    r = [4]
    def nat():
        x = 0
        while True:
            d = b[r[0]]
            r[0] += 1
            x = x * 128 + (d & 0x7f)
            if d & 0x80:
                return x
    nat(); nat(); nat()
    n = nat()
    r[0] += n
    return b[r[0]:r[0] + 16]

bad = []
for p in m["products"]:
    what = p.get("tasty") or ",".join(p["classes"])
    if p.get("source") not in srcs:
        bad.append(f"{what}: owning source {p.get('source')!r} is none of the module's")
    attrs = {c: attributes(os.path.join(out, c)) for c in p["classes"]}
    for c, a in attrs.items():
        if "Scala" not in a:
            bad.append(f"{c}: no Scala attribute")
    if p.get("tasty"):
        t = os.path.join(out, p["tasty"])
        if not os.path.exists(t):
            bad.append(f"{p['tasty']}: missing")
        elif attrs and not any(a.get("TASTY") == uuid(t) for a in attrs.values()):
            bad.append(f"{p['tasty']}: no class file carries its UUID")
print("\n".join(bad))
sys.exit(1 if bad else 0)
EOF
}

# members_check <split dir> <whole dir> <module> <module's sources> <members.txt>: the members leg's lines of the
# module, against both directories; prints what is missing.
members_check() {
  python3 - "$@" <<'EOF'
import json, os, re, struct, sys
split, whole, module, srcs, spec = sys.argv[1], sys.argv[2], sys.argv[3], set(sys.argv[4].split("\n")), sys.argv[5]

def methods(path):
    b = open(path, "rb").read()
    u2 = lambda at: struct.unpack(">H", b[at:at + 2])[0]
    count, pool, at, i = u2(8), {}, 10, 1
    while i < count:
        tag = b[at]
        at += 1
        if tag == 1:
            n = u2(at)
            pool[i] = b[at + 2:at + 2 + n].decode("utf-8", "replace")
            at += 2 + n
        elif tag in (3, 4, 9, 10, 11, 12, 17, 18):
            at += 4
        elif tag in (5, 6):
            at += 8
            i += 1
        elif tag in (7, 8, 16, 19, 20):
            at += 2
        elif tag == 15:
            at += 3
        i += 1
    at += 6
    at += 2 + 2 * u2(at)
    out = []
    for kind in ("field", "method"):
        n = u2(at)
        at += 2
        for _ in range(n):
            if kind == "method":
                out.append(pool[u2(at + 2)] + pool[u2(at + 4)])
            attrs = u2(at + 6)
            at += 8
            for _ in range(attrs):
                at += 6 + struct.unpack(">I", b[at + 2:at + 6])[0]
    return set(out)

def classes(d):
    for root, _, files in os.walk(d):
        for f in files:
            if f.endswith(".class"):
                yield os.path.relpath(os.path.join(root, f), d)[:-len(".class")]

bad = []
for line in open(spec):
    words = line.split()
    if not words or words[0].startswith("#") or words[0] != module:
        continue
    absent = words[1].startswith("!")
    pattern, members = re.compile(words[1].lstrip("!")), words[2:]
    for label, d in (("split", split), ("whole", whole)):
        m = json.load(open(os.path.join(d, "teq-products.json")))
        owner = {c: p.get("source") for p in m["products"] for c in p["classes"]}
        std = set(m.get("std", []))
        found = sorted(c for c in classes(d) if pattern.fullmatch(c))
        if absent:
            if label == "whole":
                found = [c for c in found if c + ".class" in std or owner.get(c + ".class") in srcs]
            if found:
                bad.append(f"{label}: {words[1]} matches {' '.join(found)}, which the module should not write")
            continue
        if len(found) != 1:
            bad.append(f"{label}: {words[1]} matches {len(found)} classes: {' '.join(found)}")
            continue
        f = found[0] + ".class"
        if f in std or f not in owner:
            bad.append(f"{label}: {f} is {'a std class' if f in std else 'no product'} of the manifest, not the module's")
        elif owner[f] not in srcs:
            bad.append(f"{label}: {f} is owned by {owner[f]}, none of module {module}'s sources")
        missing = [x for x in members if x not in methods(os.path.join(d, f))]
        if missing:
            bad.append(f"{label}: {f} lacks {' '.join(missing)}")
print("\n".join(bad))
sys.exit(1 if bad else 0)
EOF
}

# The products scalac is given: a directory's own classes and pickles, without the std
# classes the manifest marks, which teq's reader leaves out too (they are teq's own std until
# the one-artifact std, and would stand for scala-library's classes of the same names).
view() {
  local dir=$1 dest=$2
  mkdir -p "$dest"
  (cd "$dir" && owned "$dir") | while IFS= read -r f; do
    mkdir -p "$dest/$(dirname "$f")"
    cp "$dir/$f" "$dest/$f"
  done
}

# scalac over a module's sources against the upstream products; prints its output.
scalac() {
  local cp=$1 dest=$2
  shift 2
  local ws werror=(--scalac-option -Werror)
  [ -n "$whole_file" ] && werror=()
  ws=$(mktemp -d "$out/ws.XXXXXX") && mkdir -p "$dest" || return 1
  (cd "$ws" && COURSIER_MODE=offline timeout 300 scala-cli --power compile -S 3.8.4 --jvm system --server=false --offline -q \
    --workspace "$ws" "${werror[@]}" --classpath "$cp" -d "$dest" "$@" 2>&1)
}
# refused <status> <output>: whether scalac ran and refused the sources, scala-cli's exit 1 after scalac's count of
# errors ("2 errors found"); not a timeout (124), a signal (128 and over), a launch failure (126, 127) or an exit
# before scalac reported (a dependency not resolved offline, the JVM not started), which a negative check fails on.
refused() {
  [ "$1" = 1 ] && printf '%s\n' "$2" | sed "s/$(printf '\033')\[[0-9;]*m//g" | grep -q -E '^[0-9]+ errors? found$'
}
# oracle_status <status>: what scala-cli's exit says of the run, for a check's detail.
oracle_status() {
  case $1 in
    124) echo "scalac exit 124: the oracle's bound of 300 s" ;;
    126 | 127) echo "scalac exit $1: scala-cli did not start" ;;
    *) if [ "$1" -gt 128 ]; then echo "scalac exit $1: killed by signal $(($1 - 128))"; else echo "scalac exit $1"; fi ;;
  esac
}

cases=("$@")
every_case=""
if [ ${#cases[@]} -eq 0 ]; then
  every_case=1
  for d in tests/modules/*/; do
    piece_has "$(basename "$d")" && cases+=("$(basename "$d")")
  done
fi
# run_case <name>: one case's checks, its lines on stdout and its counts in the counters.
run_case() {
  piece_ran "$1" || return
  name=$1
  dir=tests/modules/$name
  # A case whose sources are partly made (`generate.py <dir>`: a module too large to keep, such as one past the
  # parallel parse's size) is copied beside its products and made there.
  if [ -f "$dir/generate.py" ]; then
    mkdir -p "$out/$name/case" && cp -R "$dir"/. "$out/$name/case" && python3 "$dir/generate.py" "$out/$name/case" || { echo "FAIL $name: generate.py"; fail=$((fail + 1)); return; }
    dir=$out/$name/case
  fi
  [ -d "$dir/a" ] || { echo "no case $name"; fail=$((fail + 1)); return; }
  mods=(a)
  [ -d "$dir/b" ] && mods+=(b)
  [ -d "$dir/c" ] && mods+=(c)
  expect=$dir/expect-errors.txt
  # whole.txt: the case's whole build prints another output than its split one (header, `whole.txt`).
  whole_file=""
  [ -f "$dir/whole.txt" ] && whole_file=whole.txt
  lean_differs=""
  w=$out/$name/whole
  whole_srcs=()
  for m in "${mods[@]}"; do while IFS= read -r f; do whole_srcs+=("$f"); done < <(sources "$dir/$m"); done
  "$teq" compiler build --target jvm --products "$w" --sourceroot "$dir" --classpath "$SL" "${whole_srcs[@]}" > "$out/$name.whole.log" 2>&1
  whole_code=$?
  # Split: each module against its upstream modules' products.
  cp=""
  split_failed=""
  for m in "${mods[@]}"; do
    srcs=()
    while IFS= read -r f; do srcs+=("$f"); done < <(sources "$dir/$m")
    args=(compiler build --target jvm --products "$out/$name/$m" --sourceroot "$(sroot "$m")")
    mcp=$cp
    # A module whose case has `<m>-old` is built with the products of that older version of
    # its sources first on its class path, as zinc leaves an invalidated source's classes in
    # the module's own directory: the sources are what the build compiles.
    if [ -d "$dir/$m-old" ]; then
      old=()
      while IFS= read -r f; do old+=("$f"); done < <(sources "$dir/$m-old")
      oargs=(compiler build --target jvm --products "$out/$name/$m-old" --sourceroot "$(sroot "$m")" --classpath "$SL${cp:+:$cp}")
      "$teq" "${oargs[@]}" "${old[@]}" > "$out/$name.$m-old.log" 2>&1 || split_failed="$split_failed $m-old"
      mcp=$out/$name/$m-old${cp:+:$cp}
    fi
    args+=(--classpath "$SL${mcp:+:$mcp}")
    "$teq" "${args[@]}" "${srcs[@]}" > "$out/$name.$m.log" 2>&1 || split_failed="$split_failed $m"
    cp=${cp:+$cp:}$out/$name/$m
  done
  if [ -f "$expect" ]; then
    # b misuses a: both builds fail on b's errors, the same ones.
    ok=0
    detail=""
    if [ $whole_code -ne 0 ] && [ "$split_failed" = " b" ]; then
      if diff <(cat "$out/$name.whole.log") <(cat "$out/$name.b.log") > /dev/null && diff "$expect" "$out/$name.b.log" > /dev/null; then
        ok=1
      else
        detail=$(diff "$out/$name.whole.log" "$out/$name.b.log"; diff "$expect" "$out/$name.b.log")
      fi
    else
      detail="whole exit $whole_code, split failed in:$split_failed"
    fi
    result "$name" diags $ok "$detail"
  else
    if [ $whole_code -ne 0 ] || [ -n "$split_failed" ]; then
      result "$name" build 0 "$(cat "$out/$name.whole.log"; for m in $split_failed; do cat "$out/$name.$m.log"; done)"
      return
    fi
    [ -f "$dir/inline-routes.txt" ] && { routes=$("$root/tests/support/inline-routes.sh" "$teq" "$dir" "$out/$name.routes" "$SL" 2>&1); result "$name" routes $(( $? == 0 )) "$routes"; }
    ok=1
    detail=""
    for m in "${mods[@]}"; do
      while IFS= read -r f; do
        if ! cmp -s "$out/$name/$m/$f" "$w/$f"; then
          ok=0
          detail="$detail$m: $f differs"$'\n'
        fi
      done < <(owned "$out/$name/$m")
    done
    # Modules rooted apart have keys the whole build does not: their products are their own.
    if [ -n "$whole_file" ]; then
      echo "left out $name classes: $whole_file"
    elif [ "$(sroot a)" != "$dir" ]; then
      echo "ineligible $name classes: its modules are rooted apart, their keys not the whole build's"
    else
      result "$name" classes $ok "$detail"
    fi
    ok=1
    detail=""
    for m in "${mods[@]}"; do
      log=$(manifest_check "$out/$name/$m" "$(sources "$dir/$m")") || { ok=0; detail="$detail$m: $log"$'\n'; }
    done
    result "$name" manifest $ok "$detail"
    if [ -f "$dir/members.txt" ]; then
      ok=1
      detail=""
      for m in "${mods[@]}"; do
        log=$(members_check "$out/$name/$m" "$w" "$m" "$(sources "$dir/$m")" "$dir/members.txt") || { ok=0; detail="$detail$log"$'\n'; }
      done
      result "$name" members $ok "$detail"
    fi
    ok=1
    detail=""
    sub=$out/$name/subset
    rm -rf "$sub" && mkdir -p "$sub"
    main=$(main_class "${whole_srcs[@]}")
    shaken_workers="" shaken_seeds=0 shaken_builds=0 shaken_gave=0
    [ -f "$dir/subset-workers.txt" ] && read -r shaken_workers shaken_seeds < "$dir/subset-workers.txt"
    if "$teq" compiler build --target jvm --products "$sub/whole" --sourceroot "$dir" --classpath "$sub/whole:$SL" "${whole_srcs[@]}" > "$out/$name.subset.log" 2>&1; then
      for m in "${mods[@]}"; do
        srcs=()
        while IFS= read -r f; do srcs+=("$f"); done < <(sources "$dir/$m")
        cp -R "$sub/whole" "$sub/$m"
        if ! "$teq" compiler build --target jvm --products "$sub/$m" --sourceroot "$dir" --classpath "$sub/$m:$SL" "${srcs[@]}" >> "$out/$name.subset.log" 2>&1; then
          ok=0
          detail="$detail$m alone: the build failed"$'\n'
          continue
        fi
        differs=$(diff -rq "$sub/whole" "$sub/$m" | sed "s|$sub/||g" | head -5)
        [ -z "$differs" ] || { ok=0; detail="$detail$m alone: $differs"$'\n'; }
        if [ -f "$dir/run.txt" ] && [ -n "$main" ]; then
          got=$(timeout 60 java -XX:-UsePerfData -cp "$sub/$m:$SL" "$main" 2>&1)
          [ "$got" = "$(cat "$dir/run.txt")" ] || { ok=0; detail="$detail$m alone runs: $(head -3 <<< "$got")"$'\n'; }
        fi
        # The same rebuild on several workers, each under a seed of the shaker, into a copy of its own.
        for ((seed = 1; seed <= shaken_seeds; seed++)); do
          shaken=$sub/$m.shaken
          rm -rf "${shaken:?}"
          cp -R "$sub/whole" "$shaken"
          shaken_builds=$((shaken_builds + 1))
          if ! TEQ_SERIAL_TRACE=1 TEQ_SHAKE=$seed "$teq" compiler build --target jvm --products "$shaken" --sourceroot "$dir" --classpath "$shaken:$SL" "${srcs[@]}" --threads "$shaken_workers" > "$out/$name.subset.shaken.log" 2>&1; then
            ok=0
            detail="$detail$m alone at $shaken_workers workers under TEQ_SHAKE=$seed: the build failed: $(grep -m1 -E 'error|panicked' "$out/$name.subset.shaken.log" | cut -c1-120)"$'\n'
            cat "$out/$name.subset.shaken.log" >> "$out/$name.subset.log"
            continue
          fi
          grep -q "^teq: a wait under the loader's lock gave way: " "$out/$name.subset.shaken.log" && shaken_gave=$((shaken_gave + 1))
          differs=$(diff -rq "$sub/whole" "$shaken" | sed "s|$sub/||g" | head -5)
          [ -z "$differs" ] || { ok=0; detail="$detail$m alone at $shaken_workers workers under TEQ_SHAKE=$seed: $differs"$'\n'; }
        done
      done
      [ -z "$shaken_workers" ] || echo "subset-workers $name: a wait under the loader's lock gave $shaken_gave of $shaken_builds rebuilds at $shaken_workers workers to one worker"
      if [ ${#mods[@]} -gt 1 ]; then
        last=${mods[${#mods[@]}-1]}
        rest=()
        removed=()
        for m in "${mods[@]}"; do
          while IFS= read -r f; do
            if [ "$m" = "$last" ]; then removed+=(--removed "$f"); else rest+=("$f"); fi
          done < <(sources "$dir/$m")
        done
        cp -R "$sub/whole" "$sub/removed"
        if "$teq" compiler build --target jvm --products "$sub/removed" "${removed[@]}" >> "$out/$name.subset.log" 2>&1 \
          && "$teq" compiler build --target jvm --products "$sub/rest" --sourceroot "$dir" --classpath "$sub/rest:$SL" "${rest[@]}" >> "$out/$name.subset.log" 2>&1; then
          differs=$(diff -rq "$sub/rest" "$sub/removed" | sed "s|$sub/||g" | head -5)
          [ -z "$differs" ] || { ok=0; detail="$detail$last removed: $differs"$'\n'; }
        else
          ok=0
          detail="$detail$last removed: a build failed"$'\n'
        fi
      fi
    else
      ok=0
      detail="the whole build failed: $(head -5 "$out/$name.subset.log")"
    fi
    if [ -n "$whole_file" ]; then echo "left out $name subset: $whole_file"; else result "$name" subset $ok "$detail"; fi
    # The Scala.js module's check build over scala-library writes the same pickles.
    ok=1
    detail=""
    cp=""
    for m in "${mods[@]}"; do
      srcs=()
      while IFS= read -r f; do srcs+=("$f"); done < <(sources "$dir/$m")
      if ! "$teq" compiler check --products "$out/$name/js-$m" --sourceroot "$(sroot "$m")" --std=scala-library --classpath "$SL${cp:+:$cp}" "${srcs[@]}" > "$out/$name.js-$m.log" 2>&1; then
        ok=0
        detail="$detail$(cat "$out/$name.js-$m.log")"$'\n'
      fi
      cp=${cp:+$cp:}$out/$name/js-$m
      for t in $(cd "$out/$name/$m" && find . -name '*.tasty' | LC_ALL=C sort); do
        same_pickle "$out/$name/$m/$t" "$out/$name/js-$m/$t" || { ok=0; detail="$detail$m: $t differs from the check build's"$'\n'; }
      done
    done
    result "$name" check $ok "$detail"
    # The check build over the lean std: its own pickles, scalac's to judge where they differ.
    ok=1
    detail=""
    cp=""
    lean_differs=""
    # A downstream whose check build runs a macro into a body its upstream withholds fails as
    # its products build does, with js-errors.txt's diagnostics, and has no lean products.
    lean_failed=""
    for m in "${mods[@]}"; do
      srcs=()
      while IFS= read -r f; do srcs+=("$f"); done < <(sources "$dir/$m")
      args=(compiler check --products "$out/$name/jsl-$m" --sourceroot "$(sroot "$m")")
      [ -n "$cp" ] && args+=(--classpath "$cp")
      if ! "$teq" "${args[@]}" "${srcs[@]}" > "$out/$name.jsl-$m.log" 2>&1; then
        if [ -f "$dir/js-errors.txt" ] && [ "$(sed "s|$out|\$OUT|g" "$out/$name.jsl-$m.log")" = "$(cat "$dir/js-errors.txt")" ]; then
          lean_failed="$lean_failed $m "
          continue
        fi
        ok=0
        detail="$detail$(cat "$out/$name.jsl-$m.log")"$'\n'
        continue
      fi
      cp=${cp:+$cp:}$out/$name/jsl-$m
      log=$(manifest_check "$out/$name/jsl-$m" "$(sources "$dir/$m")") || { ok=0; detail="$detail$m: $log"$'\n'; }
      for t in $(cd "$out/$name/jsl-$m" && find . -name '*.tasty' | sort); do
        cmp -s "$out/$name/jsl-$m/$t" "$out/$name/js-$m/$t" || lean_differs="$lean_differs $m:$t"
      done
    done
    result "$name" check-lean $ok "$detail"
    # And the split lean products own what the whole lean check build writes, as the JVM's split
    # and whole products do.
    ok=1
    detail=""
    if ! "$teq" compiler check --products "$out/$name/jsl-whole" --sourceroot "$dir" "${whole_srcs[@]}" > "$out/$name.jsl-whole.log" 2>&1; then
      ok=0
      detail=$(cat "$out/$name.jsl-whole.log")
    else
      for m in "${mods[@]}"; do
        [[ "$lean_failed" == *" $m "* ]] && continue
        [ -f "$out/$name/jsl-$m/teq-products.json" ] || { ok=0; detail="$detail$m: no split lean products"$'\n'; continue; }
        while IFS= read -r f; do
          cmp -s "$out/$name/jsl-$m/$f" "$out/$name/jsl-whole/$f" || { ok=0; detail="$detail$m: $f differs from the whole lean check build's"$'\n'; }
        done < <(owned "$out/$name/jsl-$m")
      done
    fi
    if [ "$(sroot a)" != "$dir" ]; then
      echo "ineligible $name check-lean-whole: its modules are rooted apart, their keys not the whole build's"
    else
      result "$name" check-lean-whole $ok "$detail"
    fi
    if [ -f "$dir/positions.txt" ]; then
      ok=1
      detail=""
      for p in $(grep -v '^#' "$dir/positions.txt" | awk '{ print $1 }' | sort -u); do
        if ! "$teq" tasty --positions "$out/$name/jsl-whole/$p" > "$out/$name.positions" 2>&1; then
          ok=0
          detail="$detail$p: $(head -2 "$out/$name.positions")"$'\n'
          continue
        fi
        missing=$(python3 - "$out/$name.positions" "$dir/positions.txt" "$p" <<'PY'
import re, sys
got = [re.sub(r' point [0-9]+', '', l.split(' ', 1)[1]) for l in open(sys.argv[1]) if re.match(r'^[0-9]+ ', l)]
want = [l.split(' ', 1)[1].strip() for l in open(sys.argv[2]) if not l.startswith('#') and l.split(' ', 1)[0] == sys.argv[3]]
i = 0
for w in want:
    while i < len(got) and got[i].strip() != w:
        i += 1
    if i == len(got):
        print(w)
        break
    i += 1
PY
)
        [ -n "$missing" ] && { ok=0; detail="$detail$p: no $missing after the lines before it"$'\n'; }
      done
      result "$name" positions $ok "$detail"
    fi
  fi
  ineligible=""
  if [ ! -f "$expect" ] && [ -z "$split_failed" ] && [ $whole_code -eq 0 ]; then
    # keys: every pickle records the key and token of the whole build's, and no token is two
    # keys', which would make the case ineligible for the bundle's identity.
    ok=1
    detail=""
    : > "$out/$name.tokens"
    for m in "${mods[@]}"; do
      for pair in "$m:$w" "jsl-$m:$out/$name/jsl-whole"; do
        pdir=$out/$name/${pair%%:*}
        wdir=${pair#*:}
        [ -f "$pdir/teq-products.json" ] || continue
        for t in $(cd "$pdir" && find . -name '*.tasty' | LC_ALL=C sort); do
          o=$(origin_of "$pdir/$t")
          printf '%s
' "$o" >> "$out/$name.tokens"
          [ "$(sroot "$m")" = "$dir" ] || continue
          [ "$o" = "$(origin_of "$wdir/$t")" ] || { ok=0; detail="$detail$m: $t records $o, the whole build $(origin_of "$wdir/$t")"$'
'; }
        done
      done
    done
    collided=$(sed 's/.*key "\(.*\)", token \(.*\)/\2 \1/' "$out/$name.tokens" | LC_ALL=C sort -u | awk '{ if ($1 == last) print; last = $1 }')
    [ -n "$collided" ] && ineligible="tokens held by two keys: $collided"
    result "$name" keys $ok "$detail"
    # inits: what the bodies of the Scala.js products say against both manifests' inits.
    ok=1
    detail=""
    ldirs_all=""
    for m in "${mods[@]}"; do ldirs_all=${ldirs_all:+$ldirs_all:}$out/$name/jsl-$m; done
    printf 'package harnessinits\n' > "$out/$name/inits.scala"
    rm -f "$out/$name/inits.txt"
    TEQ_PRODUCT_INITS="$out/$name/inits.txt" "$teq" compiler check --sourceroot "$dir" --classpath "$ldirs_all" "$out/$name/inits.scala" > "$out/$name.inits.log" 2>&1
    for m in "${mods[@]}"; do
      derived=$(awk -F'\t' -v d="$out/$name/jsl-$m" '$1 == d { print $2 }' "$out/$name/inits.txt" 2> /dev/null | LC_ALL=C sort)
      for manifest in "$out/$name/jsl-$m/teq-products.json" "$out/$name/$m/teq-products.json"; do
        [ -f "$manifest" ] || continue
        listed=$(python3 -c 'import json, sys; print("\n".join(sorted(i for e in json.load(open(sys.argv[1]))["products"] for i in e["inits"])))' "$manifest" | LC_ALL=C sort)
        [ "$derived" = "$listed" ] || { ok=0; detail="$detail$m: the bodies give [$(echo $derived)], $manifest lists [$(echo $listed)]"$'\n'; }
      done
    done
    result "$name" inits $ok "$detail"
  fi
  # A case with run.txt runs its downstream, `main` over every module or else its last module
  # over the others: on the JVM, on JavaScript, and compiled by scalac over teq's products.
  down=""
  if [ -f "$dir/run.txt" ] && [ ! -f "$expect" ]; then
    if [ -d "$dir/main" ]; then down=main; else down=${mods[${#mods[@]}-1]}; fi
    ups=()
    for m in "${mods[@]}"; do [ "$m" != "$down" ] && ups+=("$m"); done
    down_srcs=()
    while IFS= read -r f; do down_srcs+=("$f"); done < <(sources "$dir/$down")
    all_srcs=("${whole_srcs[@]}")
    [ "$down" = main ] && all_srcs+=("${down_srcs[@]}")
    jdirs=""
    ldirs=""
    for m in "${ups[@]}"; do jdirs=${jdirs:+$jdirs:}$out/$name/$m; ldirs=${ldirs:+$ldirs:}$out/$name/jsl-$m; done
    expected=$(cat "$dir/run.txt")
    js_expected=$expected
    [ -f "$dir/run.js.txt" ] && js_expected=$(cat "$dir/run.js.txt")
    whole_expected=$expected
    whole_js_expected=$js_expected
    if [ -n "$whole_file" ]; then
      whole_expected=$(cat "$dir/$whole_file")
      whole_js_expected=$whole_expected
      echo "left out $name scalac's -Werror: $whole_file"
    fi
    # jvm-run: a plain JVM program over the upstream products, and whole.
    if [ $have_java = 1 ]; then
      ok=1
      detail=""
      "$teq" compiler build --target jvm -o "$out/$name/whole.jar" --sourceroot "$dir" --classpath "$SL" "${all_srcs[@]}" > "$out/$name.run-whole.log" 2>&1 || { ok=0; detail="$(cat "$out/$name.run-whole.log")"; }
      "$teq" compiler build --target jvm -o "$out/$name/main.jar" --sourceroot "$(sroot "$down")" --classpath "$SL:$jdirs" "${down_srcs[@]}" > "$out/$name.run-split.log" 2>&1 || { ok=0; detail="$detail$(cat "$out/$name.run-split.log")"; }
      if [ -f "$dir/calls.txt" ]; then
        IFS=: read -ra producers <<< "$jdirs"
        calls_detail=$(python3 tests/support/split-methods.py --check "$dir/calls.txt" "${producers[@]}" "$out/$name/main.jar" 2>&1)
        result "$name" calls $(( $? == 0 )) "$calls_detail"
      fi
      if [ $ok = 1 ]; then
        whole_out=$(timeout 60 java -XX:-UsePerfData -cp "$out/$name/whole.jar:$SL" TeqMain 2>&1)
        split_out=$(timeout 60 java -XX:-UsePerfData -cp "$out/$name/main.jar:$jdirs:$SL" TeqMain 2>&1)
        if [ "$whole_out" != "$whole_expected" ] || [ "$split_out" != "$expected" ]; then
          ok=0
          detail="whole: $whole_out"$'\n'"split: $split_out"$'\n'"expected: $expected${whole_file:+$'\n'"whole expected: $whole_expected"}"
        fi
      fi
      result "$name" jvm-run $ok "$detail"
    fi
    # js-run: the downstream on JavaScript over the upstream's Scala.js products, and whole.
    ok=1
    detail=""
    js_failed=""
    "$teq" compiler build --sourceroot "$dir" "${all_srcs[@]}" -o "$out/$name/js-whole.js" > "$out/$name.js-whole.log" 2>&1 || { ok=0; detail="whole: $(cat "$out/$name.js-whole.log")"; }
    "$teq" compiler build --sourceroot "$(sroot "$down")" --classpath "$ldirs" "${down_srcs[@]}" -o "$out/$name/js-prod.js" > "$out/$name.js-prod.log" 2>&1 || js_failed=1
    if [ $ok = 1 ]; then
      whole_out=$(timeout 60 node "$out/$name/js-whole.js" 2>&1)
      [ "$whole_out" = "$whole_js_expected" ] || { ok=0; detail="whole: $whole_out"$'\n'"expected: $whole_js_expected"; }
    fi
    if [ -f "$dir/js-errors.txt" ]; then
      # The products build needs a body its upstream withholds, or would declare a name twice.
      got=$(sed "s|$out|\$OUT|g" "$out/$name.js-prod.log")
      if [ -z "$js_failed" ] || [ "$got" != "$(cat "$dir/js-errors.txt")" ]; then
        ok=0
        detail="$detail"$'\n'"products build (expected to fail with js-errors.txt): $got"
      fi
      # The interpreter stops where it needs the withheld body: nothing the program prints runs.
      if grep -q "is withheld from the products" "$dir/js-errors.txt"; then
        interp_out=$(timeout 60 "$teq" interp --sourceroot "$(sroot "$down")" --classpath "$ldirs" "${down_srcs[@]}" 2> "$out/$name.interp-prod.log")
        interp_code=$?
        if [ $interp_code != 1 ] || [ -n "$interp_out" ] || ! grep -q "is withheld from the products" "$out/$name.interp-prod.log"; then
          ok=0
          detail="$detail"$'\n'"interpreter over the products (expected to stop, exit 1, print nothing): exit $interp_code, printed: $interp_out"
        fi
      fi
    elif [ -n "$js_failed" ]; then
      ok=0
      detail="$detail"$'\n'"products: $(cat "$out/$name.js-prod.log")"
    else
      prod_out=$(timeout 60 node "$out/$name/js-prod.js" 2>&1)
      [ "$prod_out" = "$js_expected" ] || { ok=0; detail="$detail"$'\n'"products: $prod_out"$'\n'"expected: $js_expected"; }
    fi
    result "$name" js-run $ok "$detail"
    # interp-run: the downstream in the interpreter over the upstream's Scala.js products and
    # whole, the same output and exit, and that output the case's (run.txt, or run.js.txt).
    if [ ! -f "$dir/js-errors.txt" ] && [ -n "$whole_file" ]; then
      # Each run to its own file; the warnings, which tell the statement the case is about, are not the output.
      whole_i=$(timeout 60 "$teq" interp --sourceroot "$dir" "${all_srcs[@]}" 2> /dev/null)
      whole_c=$?
      prod_i=$(timeout 60 "$teq" interp --sourceroot "$(sroot "$down")" --classpath "$ldirs" "${down_srcs[@]}" 2> /dev/null)
      prod_c=$?
      ok=1
      [ "$whole_i" = "$whole_expected" ] && [ "$prod_i" = "$expected" ] && [ $whole_c = 0 ] && [ $prod_c = 0 ] || ok=0
      result "$name" interp-run $ok "whole (exit $whole_c): $whole_i"$'\n'"products (exit $prod_c): $prod_i"$'\n'"expected: $expected"$'\n'"whole expected: $whole_expected"
    elif [ ! -f "$dir/js-errors.txt" ]; then
      whole_i=$(timeout 60 "$teq" interp --sourceroot "$dir" "${all_srcs[@]}" 2>&1)
      whole_c=$?
      prod_i=$(timeout 60 "$teq" interp --sourceroot "$(sroot "$down")" --classpath "$ldirs" "${down_srcs[@]}" 2>&1)
      prod_c=$?
      whole_i=$(output_without_summary "$whole_i")
      prod_i=$(output_without_summary "$prod_i")
      ok=1
      [ "$whole_i" = "$prod_i" ] && [ $whole_c = 0 ] && [ $prod_c = 0 ] || ok=0
      [ "$whole_i" = "$expected" ] || [ "$whole_i" = "$js_expected" ] || ok=0
      result "$name" interp-run $ok "whole (exit $whole_c): $whole_i"$'\n'"products (exit $prod_c): $prod_i"$'\n'"expected: $expected"
    fi
    # bundle: the whole build's JavaScript and the products build's, byte for byte.
    if [ -n "$whole_file" ]; then
      echo "left out $name bundle: $whole_file"
    elif [ -n "$ineligible" ]; then
      deferred_count=$((deferred_count + 1))
      not_run=$((not_run + 1))
      echo "ineligible $name bundle: $ineligible"
    elif [ ! -f "$dir/js-errors.txt" ] && [ -z "$js_failed" ]; then
      ok=1
      detail=""
      cmp -s "$out/$name/js-whole.js" "$out/$name/js-prod.js" || { ok=0; detail="one file: $(diff "$out/$name/js-whole.js" "$out/$name/js-prod.js" | head -8)"; }
      variants=("--release" "--split" "--release --split")
      while IFS= read -r line; do [ -n "$line" ] && variants+=("--split $line" "--release --split $line"); done < <(cat "$dir/bundle-flags.txt" 2> /dev/null)
      v=0
      for flags in "${variants[@]}"; do
        v=$((v + 1))
        wv=$out/$name/bundle-whole-$v
        pv=$out/$name/bundle-prod-$v
        case "$flags" in
          *--split*) wo=(${flags/--split/--split $wv}); po=(${flags/--split/--split $pv}) ;;
          *) wo=($flags -o $wv.js); po=($flags -o $pv.js) ;;
        esac
        "$teq" compiler build --sourceroot "$dir" "${wo[@]}" "${all_srcs[@]}" > "$out/$name.bundle-$v.log" 2>&1 || { ok=0; detail="$detail"$'\n'"$flags whole: $(cat "$out/$name.bundle-$v.log")"; continue; }
        "$teq" compiler build --sourceroot "$(sroot "$down")" "${po[@]}" --classpath "$ldirs" "${down_srcs[@]}" >> "$out/$name.bundle-$v.log" 2>&1 || { ok=0; detail="$detail"$'\n'"$flags products: $(cat "$out/$name.bundle-$v.log")"; continue; }
        if [ -d "$wv" ]; then
          diff -r "$wv" "$pv" > "$out/$name.bundle-$v.diff" 2>&1 || { ok=0; detail="$detail"$'\n'"$flags: $(head -8 "$out/$name.bundle-$v.diff")"; }
        else
          cmp -s "$wv.js" "$pv.js" || { ok=0; detail="$detail"$'\n'"$flags: $(diff "$wv.js" "$pv.js" | head -8)"; }
        fi
      done
      while IFS= read -r absent; do
        [ -n "$absent" ] || continue
        if grep -q -- "$absent" "$out/$name/js-prod.js" "$out/$name/js-whole.js"; then ok=0; detail="$detail"$'\n'"$absent is in the output"; fi
      done < <(cat "$dir/absent.txt" 2> /dev/null)
      result "$name" bundle $ok "$detail"
    elif [ ! -f "$dir/js-errors.txt" ] && [ -n "$js_failed" ]; then
      echo "left out $name bundle: the products' JavaScript build failed (see js-run)"
    fi
  fi
  if [ $have_scalac = 0 ]; then
    skipped=$((skipped + 1))
    return
  fi
  # scalac types each downstream module against the upstream products.
  for m in "${mods[@]}"; do [ -d "$out/$name/$m" ] && view "$out/$name/$m" "$out/$name/view-$m"; done
  # scalac reads each module's pickles, the upstream modules' views on the class path.
  if [ ! -f "$expect" ]; then
    cp=""
    for m in "${mods[@]}"; do
      cp=${cp:+$cp:}$out/$name/view-$m
      tastys=$(cd "$out/$name/view-$m" && find . -name '*.tasty' | LC_ALL=C sort | sed "s|^\./|$out/$name/view-$m/|")
      [ -n "$tastys" ] && printf 'read\t%s\t%s\t%s\n' "$name readtasty-$m" "$cp" "$(printf '%s\t' $tastys | sed 's/\t$//')" >> "$out/fromtasty.d/$worker"
    done
  fi
  cp=$out/$name/view-a
  for m in "${mods[@]:1}"; do
    srcs=()
    while IFS= read -r f; do srcs+=("$(at_root "$f")"); done < <(sources "$dir/$m")
    log=$(scalac "$cp" "$out/$name/scalac-$m" "${srcs[@]}")
    code=$?
    if [ -f "$expect" ]; then
      refused $code "$log" && ok=1 || ok=0
      [ $ok = 1 ] && scalac_refused=$((scalac_refused + 1))
      [ $ok = 1 ] || log="the oracle did not refuse $m as scalac: $(oracle_status $code)"$'\n'"$log"
    else
      [ $code -eq 0 ] && ok=1 || ok=0
      [ $ok = 1 ] && scalac_ok=$((scalac_ok + 1))
      [ $ok = 1 ] || log="$(oracle_status $code)"$'\n'"$log"
    fi
    result "$name" "scalac-$m" $ok "$log"
    cp=$cp:$out/$name/view-$m
  done
  # scalac-run: scalac's classes of the downstream run over teq's class files of the upstream.
  if [ -n "$down" ] && [ $have_java = 1 ]; then
    ok=1
    detail=""
    if [ "$down" = main ]; then
      srcs=()
      for f in "${down_srcs[@]}"; do srcs+=("$(at_root "$f")"); done
      log=$(scalac "$cp" "$out/$name/scalac-main" "${srcs[@]}") || { ok=0; detail=$log; }
    fi
    if [ $ok = 1 ]; then
      main=$(main_class "${down_srcs[@]}")
      got=$(timeout 60 java -XX:-UsePerfData -cp "$out/$name/scalac-$down:$jdirs:$SL" "$main" 2>&1)
      [ "$got" = "$expected" ] || { ok=0; detail="$main printed: $got"$'\n'"expected: $expected"; }
    fi
    result "$name" scalac-run $ok "$detail"
  fi
  # scalac-whole, scalac-apart: (a case with whole.txt) scalac's own two builds print the same two outputs.
  if [ -n "$whole_file" ] && [ -n "$down" ] && [ $have_java = 1 ]; then
    main=$(main_class "${down_srcs[@]}")
    srcs=()
    for f in "${all_srcs[@]}"; do srcs+=("$(at_root "$f")"); done
    ok=1
    detail=$(scalac "$SL" "$out/$name/scalac-whole" "${srcs[@]}") || ok=0
    if [ $ok = 1 ]; then
      got=$(timeout 60 java -XX:-UsePerfData -cp "$out/$name/scalac-whole:$SL" "$main" 2>&1)
      [ "$got" = "$whole_expected" ] && detail="" || { ok=0; detail="$main printed: $got"$'\n'"expected: $whole_expected"; }
    fi
    result "$name" scalac-whole $ok "$detail"
    ok=1
    cp=$SL
    for m in "${ups[@]}" "$down"; do
      srcs=()
      while IFS= read -r f; do srcs+=("$(at_root "$f")"); done < <(sources "$dir/$m")
      [ $ok = 1 ] && { detail=$(scalac "$cp" "$out/$name/scalac-apart-$m" "${srcs[@]}") || ok=0; }
      cp=$out/$name/scalac-apart-$m:$cp
    done
    if [ $ok = 1 ]; then
      got=$(timeout 60 java -XX:-UsePerfData -cp "$cp" "$main" 2>&1)
      [ "$got" = "$expected" ] && detail="" || { ok=0; detail="$main printed: $got"$'\n'"expected: $expected"; }
    fi
    result "$name" scalac-apart $ok "$detail"
  fi
  # over-scalac: teq's downstream modules over scalac's upstream ones.
  if [ -f "$dir/over-scalac.txt" ] && [ ! -f "$expect" ]; then
    ok=1
    detail=""
    cp=""
    for m in "${mods[@]}"; do
      srcs=()
      if grep -qx "$m" "$dir/over-scalac.txt"; then
        while IFS= read -r f; do srcs+=("$(at_root "$f")"); done < <(sources "$dir/$m")
        log=$(scalac "${cp:-$SL}" "$out/$name/over-$m" "${srcs[@]}") || { ok=0; detail="$detail$m by scalac: $log"$'\n'; break; }
      else
        while IFS= read -r f; do srcs+=("$f"); done < <(sources "$dir/$m")
        "$teq" compiler build --target jvm --products "$out/$name/over-$m" --sourceroot "$(sroot "$m")" --classpath "$SL${cp:+:$cp}" "${srcs[@]}" > "$out/$name.over-$m.log" 2>&1 \
          || { ok=0; detail="$detail$m by teq: $(cat "$out/$name.over-$m.log")"$'\n'; break; }
      fi
      cp=${cp:+$cp:}$out/$name/over-$m
    done
    if [ $ok = 1 ] && [ -f "$dir/run.txt" ] && [ $have_java = 1 ]; then
      last=${mods[${#mods[@]}-1]}
      lsrcs=()
      while IFS= read -r f; do lsrcs+=("$f"); done < <(sources "$dir/$last")
      main=$(main_class "${lsrcs[@]}")
      got=$(timeout 60 java -XX:-UsePerfData -cp "$cp:$SL" "$main" 2>&1)
      [ "$got" = "$(cat "$dir/run.txt")" ] || { ok=0; detail="$main printed: $got"$'\n'"expected: $(cat "$dir/run.txt")"; }
    fi
    result "$name" over-scalac $ok "$detail"
    if [ $ok = 1 ] && [ -f "$dir/over-scalac-js.txt" ] && [ -f "$dir/run.txt" ] && [ $have_node = 1 ]; then
      jok=1
      jdetail=""
      last=${mods[${#mods[@]}-1]}
      up=""
      for m in "${mods[@]}"; do [ "$m" = "$last" ] || up=${up:+$up:}$out/$name/over-$m; done
      jsrcs=()
      while IFS= read -r f; do jsrcs+=("$f"); done < <(sources "$dir/$last")
      want=$(cat "$dir/run.txt")
      if "$teq" compiler build --sourceroot "$(sroot "$last")" --classpath "$up" "${jsrcs[@]}" -o "$out/$name/over-js.js" > "$out/$name.over-js.log" 2>&1; then
        got=$(timeout 60 node "$out/$name/over-js.js" 2>&1)
        [ "$got" = "$want" ] || { jok=0; jdetail="${jdetail}js: $got"$'\n'; }
      else
        jok=0; jdetail="${jdetail}js build: $(head -20 "$out/$name.over-js.log")"$'\n'
      fi
      if "$teq" compiler build --sourceroot "$(sroot "$last")" --classpath "$up" "${jsrcs[@]}" --split "$out/$name/over-split" > "$out/$name.over-split.log" 2>&1; then
        got=$(timeout 60 node "$out/$name/over-split/main.mjs" 2>&1)
        [ "$got" = "$want" ] || { jok=0; jdetail="${jdetail}split: $got"$'\n'; }
      else
        jok=0; jdetail="${jdetail}split build: $(head -20 "$out/$name.over-split.log")"$'\n'
      fi
      got=$(timeout 120 "$teq" interp --classpath "$up" "${jsrcs[@]}" 2>&1)
      [ "$got" = "$want" ] || { jok=0; jdetail="${jdetail}interp: $got"$'\n'; }
      [ $jok = 1 ] || jdetail="$jdetail""expected: $want"
      result "$name" over-scalac-js $jok "$jdetail"
      # over-scalac-lean: the last module's lean check build over scalac's upstream products, its
      # pickles read by scalac (`readjs`, the upstream's classes on the class path): a selection of an
      # upstream member keeps the declaration's signature through the lean std's bindings.
      if [ $have_scalac = 1 ]; then
        if "$teq" compiler check --products "$out/$name/over-lean" --sourceroot "$(sroot "$last")" --classpath "$up" "${jsrcs[@]}" > "$out/$name.over-lean.log" 2>&1; then
          tastys=$(cd "$out/$name/over-lean" && find . -name '*.tasty' | LC_ALL=C sort | sed "s|^\./|$out/$name/over-lean/|")
          [ -n "$tastys" ] && printf 'readjs\t%s\t%s\t%s\n' "$name over-scalac-lean" "$up:$out/$name/over-lean" "$(printf '%s\t' $tastys | sed 's/\t$//')" >> "$out/fromtasty.jobs"
        else
          result "$name" over-scalac-lean 0 "lean check build: $(head -20 "$out/$name.over-lean.log")"
        fi
      fi
    fi
  fi
  # over-scalac-errors: a case with expect-errors.txt, over-scalac.txt and over-scalac-errors.txt has its last module,
  # built by teq over scalac's builds of the modules over-scalac.txt names, fail with that file's diagnostics, so that
  # teq's reading of scalac's classes is held to a refusal as over-scalac holds a running case's to its output.
  if [ -f "$dir/over-scalac.txt" ] && [ -f "$expect" ] && [ -f "$dir/over-scalac-errors.txt" ]; then
    ok=1
    detail=""
    cp=""
    last=${mods[${#mods[@]}-1]}
    for m in "${mods[@]}"; do
      srcs=()
      if grep -qx "$m" "$dir/over-scalac.txt"; then
        while IFS= read -r f; do srcs+=("$(at_root "$f")"); done < <(sources "$dir/$m")
        log=$(scalac "${cp:-$SL}" "$out/$name/overe-$m" "${srcs[@]}") || { ok=0; detail="$detail$m by scalac: $log"$'\n'; break; }
      else
        while IFS= read -r f; do srcs+=("$f"); done < <(sources "$dir/$m")
        if "$teq" compiler build --target jvm --products "$out/$name/overe-$m" --sourceroot "$(sroot "$m")" --classpath "$SL${cp:+:$cp}" "${srcs[@]}" > "$out/$name.overe-$m.log" 2>&1; then
          [ "$m" = "$last" ] && { ok=0; detail="$detail$m by teq over scalac's modules built, where over-scalac-errors.txt holds its refusal"$'\n'; }
        elif [ "$m" != "$last" ]; then
          ok=0; detail="$detail$m by teq: $(cat "$out/$name.overe-$m.log")"$'\n'; break
        elif ! diff "$dir/over-scalac-errors.txt" "$out/$name.overe-$m.log" > /dev/null; then
          ok=0; detail="$detail$(diff "$dir/over-scalac-errors.txt" "$out/$name.overe-$m.log")"$'\n'
        fi
      fi
      cp=${cp:+$cp:}$out/$name/overe-$m
    done
    result "$name" over-scalac-errors $ok "$detail"
  fi
  # scalac-client: scalac's client over teq's products and over scalac's.
  if [ -d "$dir/client" ] && [ -f "$dir/client.txt" ] && [ ! -f "$expect" ] && [ $have_java = 1 ]; then
    csrcs=()
    while IFS= read -r f; do csrcs+=("$(at_root "$f")"); done < <(sources "$dir/client")
    want=$(cat "$dir/client.txt")
    main=$(main_class "${csrcs[@]}")
    for side in teq scalac cross; do
      [ $side != teq ] && [ ! -f "$dir/over-scalac.txt" ] && continue
      ok=1
      detail=""
      ccp=""
      rcp=""
      for m in "${mods[@]}"; do
        if [ $side = teq ]; then
          ccp=${ccp:+$ccp:}$out/$name/view-$m
          rcp=${rcp:+$rcp:}$out/$name/$m
        elif grep -qx "$m" "$dir/over-scalac.txt"; then
          [ -d "$out/$name/over-$m" ] || { ok=0; detail="no over-scalac products of $m"; }
          ccp=${ccp:+$ccp:}$out/$name/over-$m
          if [ $side = scalac ]; then rcp=$ccp; else rcp=${rcp:+$rcp:}$out/$name/$m; fi
        fi
      done
      # The cross side runs the classes the scalac side compiled.
      if [ $ok = 1 ] && [ $side != cross ]; then
        log=$(scalac "$ccp:$SL" "$out/$name/client-$side" "${csrcs[@]}") || { ok=0; detail="client by scalac: $log"; }
      fi
      [ $side = cross ] && { [ -d "$out/$name/client-scalac" ] || { ok=0; detail="no client of the scalac side"; }; }
      [ $side = cross ] && side_dir=client-scalac || side_dir=client-$side
      if [ $ok = 1 ]; then
        got=$(timeout 60 java -XX:-UsePerfData -cp "$out/$name/$side_dir:$rcp:$SL" "$main" 2>&1)
        [ "$got" = "$want" ] || { ok=0; detail="$main printed: $got"$'\n'"expected: $want"; }
      fi
      result "$name" "scalac-client-$side" $ok "$detail"
    done
  fi
  # And against the lean check build's pickles where they are not the scala-library build's.
  [ -n "$lean_differs" ] || return
  for m in "${mods[@]}"; do [ -d "$out/$name/jsl-$m" ] && view "$out/$name/jsl-$m" "$out/$name/viewl-$m"; done
  cp=$out/$name/viewl-a
  for m in "${mods[@]:1}"; do
    srcs=()
    while IFS= read -r f; do srcs+=("$(at_root "$f")"); done < <(sources "$dir/$m")
    log=$(scalac "$cp" "$out/$name/scalacl-$m" "${srcs[@]}")
    [ $? -eq 0 ] && ok=1 || ok=0
    [ $ok = 1 ] && scalac_ok=$((scalac_ok + 1))
    result "$name" "scalac-lean-$m" $ok "$log (the lean pickles that differ:$lean_differs)"
    cp=$cp:$out/$name/viewl-$m
  done
}
# A worker runs one case alone (tests/modules.sh --worker <out> <index> <name>): its lines into
# <out>/results/<index>.out, its counts into <out>/results/<index>.counts once it ends, its reads of pickles into
# <out>/fromtasty.d/<index>.
if [ -n "$worker" ]; then
  run_case "$1" > "$out/results/$worker.out" 2>&1
  echo "$pass $fail $known_count $deferred_count $skipped $scalac_ok $scalac_refused $stale $not_run" > "$out/results/$worker.counts.part"
  mv "$out/results/$worker.counts.part" "$out/results/$worker.counts"
  exit 0
fi
# The cases JOBS at a time (by default the machine's processors), each in a worker of its own, their lines printed
# and their counts added in the cases' order as each ends; a case whose worker ended without its counts fails. The
# reads of the cases' pickles are gathered in the same order for the one reader after them.
JOBS=${JOBS:-$(getconf _NPROCESSORS_ONLN 2> /dev/null || echo 4)}
mkdir -p "$out/results" "$out/fromtasty.d"
. tests/support/pending.sh
pending_begin modules "$out/results" "${pending_args[@]}"
[ -z "$PIECE" ] && [ -n "$every_case" ] || PENDING_PARTIAL=1
# every program of the list's, for a piece (or a run over named programs) to tell a deleted one's entry from another's
for d in tests/modules/*/; do [ -d "$d" ] && basename "$d"; done > "$out/results/inventory"
PENDING_INVENTORY=$out/results/inventory
i=0
for name in "${cases[@]}"; do
  echo "$i $name"
  i=$((i + 1))
done | xargs -P "$JOBS" -n 2 bash -c 'bash "$0" --worker "$1" "$2" "$3"; echo $? > "$1/results/$2.exit"' "$root/tests/modules.sh" "$out" \
  2> "$out/results/dealer.err" &
dealer=$!
i=0
for name in "${cases[@]}"; do
  while [ ! -e "$out/results/$i.counts" ] && kill -0 $dealer 2> /dev/null; do sleep 1; done
  # a listed case's failures are not printed; a stale line of known.txt or deferred.txt is, whatever the case
  if pending_listed "$name"; then grep -v '^FAIL ' "$out/results/$i.out" 2> /dev/null; grep ' and passes now (take it off: --update)$' "$out/results/$i.out" 2> /dev/null; else cat "$out/results/$i.out" 2> /dev/null; fi
  if [ -e "$out/results/$i.counts" ] && read -r p f k d s so sr st nr < "$out/results/$i.counts"; then
    pass=$((pass + p)) known_count=$((known_count + k)) deferred_count=$((deferred_count + d))
    skipped=$((skipped + s)) scalac_ok=$((scalac_ok + so)) scalac_refused=$((scalac_refused + sr))
    stale=$((stale + st)) not_run=$((not_run + nr))
    # one outcome a case: a failure, then a listed check's failure, then a check not run, then a pass
    if [ "$f" -gt 0 ]; then
      pending_listed "$name" || fail=$((fail + f))
      pending_fail "$name" "$(grep '^FAIL ' "$out/results/$i.out" | grep -v ' and passes now (take it off: --update)$' | head -1 | sed 's/^FAIL //')"
    elif [ "$k" -gt 0 ] || [ "$((d - nr))" -gt 0 ]; then
      # (an ineligible bundle leg is counted deferred too, and is not run: `nr`)
      pending_known "$name" "$(listed_failure "$name" "$out/results/$i.out")"
    elif [ "$nr" -gt 0 ] || [ "$s" -gt 0 ]; then
      pending_skip "$name" "$(grep -m1 -E '^ineligible ' "$out/results/$i.out" || echo "no scala-cli: scalac checked none of its modules")"
    else
      pending_pass "$name"
    fi
  else
    pending_listed "$name" || {
      fail=$((fail + 1))
      echo "FAIL $name worker: the case's worker ended without its counts (exit $(cat "$out/results/$i.exit" 2> /dev/null || echo none))"
    }
    pending_fail "$name" "the case's worker ended without its counts"
  fi
  cat "$out/fromtasty.d/$i" >> "$out/fromtasty.jobs" 2> /dev/null
  i=$((i + 1))
done
wait $dealer
[ ! -s "$out/results/dealer.err" ] || { echo "the workers' dealer said:"; head -20 "$out/results/dealer.err"; }
# The own directory named twice on the class path is read once, through its manifest: a source
# that no longer defines `Old` while naming it is refused, and the directory is left as it was.
if [ -n "$every_case" ]; then
  if piece_has own-twice; then
    piece_ran own-twice
    od=$out/own-twice
    mkdir -p "$od"
    printf 'package test\nobject Old:\n  def n: Int = 42\n' > "$od/A.scala"
    ok=1
    detail=""
    if "$teq" compiler build --target jvm --products "$od/out" --sourceroot "$od" --classpath "$od/out:$SL" "$od/A.scala" > "$od/log" 2>&1; then
      cp -R "$od/out" "$od/before"
      printf 'package test\nobject New:\n  def n: Int = Old.n\n' > "$od/A.scala"
      if "$teq" compiler build --target jvm --products "$od/out" --sourceroot "$od" --classpath "$od/out:$od/out:$SL" "$od/A.scala" >> "$od/log" 2>&1; then
        ok=0
        detail="the build naming its own removed object succeeded"$'\n'
      fi
      grep -q "Not found: Old" "$od/log" || { ok=0; detail="$detail$(tail -3 "$od/log")"$'\n'; }
      diff -rq "$od/before" "$od/out" > /dev/null || { ok=0; detail="${detail}the directory changed"; }
    else
      ok=0
      detail="the first build failed: $(head -3 "$od/log")"
    fi
    result own-twice subset $ok "$detail"
  fi
  # A definition moved to another source keeps its products through the build of the source it
  # left, and through that source's removal: the build of the new owner alone, then of the old
  # one alone (or its manifest-only removal), and the downstream runs over the directory.
  if piece_has own-moved; then
    piece_ran own-moved
    od=$out/own-moved
    mkdir -p "$od"
    printf 'package move\nobject X { def n: Int = 42 }\nobject A\n' > "$od/A.scala"
    printf 'package move\nobject B\n' > "$od/B.scala"
    printf '@main def run(): Unit = println(move.X.n)\n' > "$od/Use.scala"
    ok=1
    detail=""
    own=(--target jvm --products "$od/out" --sourceroot "$od" --classpath "$od/out:$SL")
    if "$teq" compiler build "${own[@]}" "$od/A.scala" "$od/B.scala" > "$od/log" 2>&1; then
      printf 'package move\nobject A\n' > "$od/A.scala"
      printf 'package move\nobject X { def n: Int = 43 }\nobject B\n' > "$od/B.scala"
      "$teq" compiler build "${own[@]}" "$od/B.scala" >> "$od/log" 2>&1 || { ok=0; detail="${detail}the new owner's build failed"$'\n'; }
      cp -R "$od/out" "$od/removed"
      "$teq" compiler build "${own[@]}" "$od/A.scala" >> "$od/log" 2>&1 || { ok=0; detail="${detail}the old owner's build failed"$'\n'; }
      "$teq" compiler build --target jvm --products "$od/removed" --removed "$od/A.scala" >> "$od/log" 2>&1 || { ok=0; detail="${detail}the removal failed"$'\n'; }
      for d in out removed; do
        for f in move/X.class 'move/X$.class' move/X.tasty; do
          [ -f "$od/$d/$f" ] || { ok=0; detail="$detail$d: $f is gone"$'\n'; }
        done
      done
      if [ $have_java = 1 ] && "$teq" compiler build --target jvm -o "$od/use.jar" --classpath "$od/out:$SL" "$od/Use.scala" >> "$od/log" 2>&1; then
        got=$(timeout 60 java -XX:-UsePerfData -cp "$od/use.jar:$od/out:$SL" run 2>&1)
        [ "$got" = 43 ] || { ok=0; detail="${detail}the downstream printed: $(head -3 <<< "$got")"$'\n'; }
      elif [ $have_java = 1 ]; then
        ok=0
        detail="${detail}the downstream's build failed: $(tail -3 "$od/log")"
      fi
    else
      ok=0
      detail="the first build failed: $(head -3 "$od/log")"
    fi
    result own-moved subset $ok "$detail"
  fi
  # A publication killed after its files and before its manifest (`TEQ_CUT_PUBLICATION`) is
  # undone by the next build that reads the directory: a downstream built then reads the last
  # whole publication's products, and the directory is that publication's byte for byte; the
  # build after it publishes the new ones.
  if piece_has own-cut; then
    piece_ran own-cut
    od=$out/own-cut
    mkdir -p "$od"
    printf 'package cut\nobject A:\n  def n: Int = 1\n' > "$od/A.scala"
    printf '@main def run(): Unit = println(cut.A.n)\n' > "$od/Use.scala"
    ok=1
    detail=""
    own=(--target jvm --products "$od/out" --sourceroot "$od" --classpath "$od/out:$SL")
    if "$teq" compiler build "${own[@]}" "$od/A.scala" > "$od/log" 2>&1; then
      cp -R "$od/out" "$od/before"
      printf 'package cut\nobject A:\n  def n: Int = 2\n' > "$od/A.scala"
      TEQ_CUT_PUBLICATION=1 "$teq" compiler build "${own[@]}" "$od/A.scala" >> "$od/log" 2>&1 && { ok=0; detail="${detail}the cut build exited 0"$'\n'; }
      [ -d "$od/out.teq-stage" ] || { ok=0; detail="${detail}the cut build left no staging directory"$'\n'; }
      if [ $have_java = 1 ]; then
        "$teq" compiler build --target jvm -o "$od/use.jar" --classpath "$od/out:$SL" "$od/Use.scala" >> "$od/log" 2>&1 || { ok=0; detail="${detail}the downstream's build failed"$'\n'; }
        diff -r "$od/before" "$od/out" > /dev/null && [ ! -d "$od/out.teq-stage" ] || { ok=0; detail="${detail}the directory is not the last publication's: $(diff -rq "$od/before" "$od/out" | head -3)"$'\n'; }
        got=$(timeout 60 java -XX:-UsePerfData -cp "$od/use.jar:$od/out:$SL" run 2>&1)
        [ "$got" = 1 ] || { ok=0; detail="${detail}the downstream over the undone directory printed: $(head -3 <<< "$got")"$'\n'; }
        "$teq" compiler build "${own[@]}" "$od/A.scala" >> "$od/log" 2>&1 || { ok=0; detail="${detail}the next publication failed"$'\n'; }
        got=$(timeout 60 java -XX:-UsePerfData -cp "$od/use.jar:$od/out:$SL" run 2>&1)
        [ "$got" = 2 ] || { ok=0; detail="${detail}the downstream over the next publication printed: $(head -3 <<< "$got")"$'\n'; }
      fi
    else
      ok=0
      detail="the first build failed: $(head -3 "$od/log")"
    fi
    result own-cut subset $ok "$detail"
  fi
  # A class a quote declares, one class across its expansions, that two sources of a module expand:
  # held by the first source's products, used by the second's (`Entry::uses`), it stays through each
  # source's build alone, through the removal of the first and through the first's edit that stops
  # its expansion, the second taking it with the runtime classes its body needs (a sequence pattern's
  # helpers), and the first takes it when added after the second was built alone; with a second shared
  # class, and the second source holding a local class of its own beside its record of what it uses;
  # the directory each time a clean build's byte for byte, its manifest included, and a
  # scalac-compiled consumer of the second source's object runs over it. In the quote's package the
  # class falls under the TASTy product of its name (`product_of`), the second source's object
  # (`grouped`) or the first's (`first`), and moves into and out of it. Over a directory written
  # before the manifest recorded uses (the class among the std classes of each source that needs it),
  # the first source built again and then removed, the consumer runs and every file the manifest
  # names is there; both built again, the directory is a clean build's.
  if piece_has own-shared; then
    piece_ran own-shared
    od=$out/own-shared
    mkdir -p "$od/a" "$od/d"
    printf 'package osa\nimport scala.quoted.*\ntrait Pair:\n  def dead: Int\nobject Mac:\n  inline def make: Pair = ${ impl }\n  def impl(using Quotes): Expr[Pair] =\n    %s{ class Box extends Pair { def dead: Int = Array(1, 2) match { case Array(a, rest*) => a + rest.length }; def bonus: Int = 3 }; class Crate { def n: Int = 4 }; new Box }\n' "'" > "$od/a/Mac.scala"
    printf 'package osd\n@main def later(): Unit = println(osb.Last.value.dead)\n@main def grouped(): Unit = println(osa.Box.value.dead)\n@main def firstly(): Unit = println(osa.First.value.dead)\n' > "$od/d/Later.scala"
    ok=1
    detail=""
    sb() { "$teq" compiler build --target jvm --sourceroot "$od" "$@"; }
    # first <layout> <package> <first's object> <second's object>: the module's sources
    first() {
      mkdir -p "$od/$1/b"
      printf 'package %s\nobject %s:\n  val value: osa.Pair = %s\n' "$2" "$3" "${5:-osa.Mac.make}" > "$od/$1/b/A.scala"
      [ -n "${5:-}" ] && return
      printf 'package %s\nobject %s:\n  val value: osa.Pair = osa.Mac.make\n  def unique: osa.Pair =\n    class Unique extends osa.Pair { def dead: Int = 5 }\n    new Unique\n' "$2" "$4" > "$od/$1/b/Z.scala"
    }
    layouts="plain:osb:First:Last:later grouped:osa:First:Box:grouped first:osa:Box:First:firstly"
    # legacy <dir>: its manifest as a build before `uses` wrote it (each one-class holder's shared class listed among
    # the std classes, with the holder's, of the .tasty entry of every source that holds or uses it)
    legacy() {
      python3 - "$1" <<'EOP'
import json, os, sys
p = os.path.join(sys.argv[1], 'teq-products.json')
m = json.load(open(p))
es = m['products']
for f in sorted({u for e in es for u in e.get('uses', [])}):
    h = next(e for e in es if f in e['classes'])
    sources = {h['source']} | {e['source'] for e in es if f in e.get('uses', [])}
    for e in es:
        if e['source'] in sources and e.get('tasty'):
            e['std'] = sorted(set(e['std']) | {f} | set(h['std']))
    h['classes'].remove(f)
for e in es:
    e.pop('uses', None)
m['products'] = [e for e in es if e.get('tasty') or e['classes']]
m['std'] = sorted({s for e in m['products'] for s in e['std']})
json.dump(m, open(p, 'w'), indent=2)
EOP
    }
    # named <label> <dir>: every file the manifest names is in the directory
    named() {
      local missing
      missing=$(python3 -c "
import json, os, sys
d = sys.argv[1]; m = json.load(open(os.path.join(d, 'teq-products.json')))
fs = set(m.get('std', []))
for e in m['products']:
    fs |= set(([e['tasty']] if e.get('tasty') else []) + e['classes'] + e.get('std', []) + e.get('uses', []))
print(' '.join(sorted(f for f in fs if not os.path.exists(os.path.join(d, f)))))" "$2")
      [ -z "$missing" ] || { ok=0; detail="$detail$n, $1: the manifest names missing files: $missing"$'\n'; }
    }
    sb --products "$od/ap" --classpath "$SL" "$od/a/Mac.scala" > "$od/log" 2>&1 || { ok=0; detail="${detail}a's build failed"$'\n'; }
    for l in $layouts; do
      IFS=: read -r n pkg ao zo main <<< "$l"
      first "$n" "$pkg" "$ao" "$zo"
      sb --products "$od/$n/bp" --classpath "$od/$n/bp:$od/ap:$SL" "$od/$n/b/A.scala" "$od/$n/b/Z.scala" >> "$od/log" 2>&1 || { ok=0; detail="${detail}$n: b's build failed"$'\n'; }
    done
    if [ $ok = 1 ] && [ $have_scalac = 1 ] && [ $have_java = 1 ]; then
      view "$od/ap" "$od/ap-view"
      view "$od/plain/bp" "$od/plain-view"
      view "$od/grouped/bp" "$od/grouped-view"
      log=$(scalac "$od/plain-view:$od/grouped-view:$od/ap-view:$SL" "$od/use" "$od/d/Later.scala")
      [ $? = 0 ] || { ok=0; detail="${detail}scalac's consumer failed: $(head -3 <<< "$log")"$'\n'; }
      for l in $layouts; do
        IFS=: read -r n pkg ao zo main <<< "$l"
        lb=$od/$n
        runs() {
          local got
          got=$(timeout 60 java -XX:-UsePerfData -cp "$od/use:$2:$od/ap:$SL" "osd.$main" 2>&1)
          [ "$got" = 2 ] || { ok=0; detail="$detail$n, $1: the consumer printed $(head -2 <<< "$got")"$'\n'; }
        }
        same() { diff -r "$2" "$3" > /dev/null || { ok=0; detail="$detail$n, $1: $(diff -rq "$2" "$3" | head -3)"$'\n'; }; }
        runs clean "$lb/bp"
        for f in A Z; do
          cp -R "$lb/bp" "$lb/alone-$f"
          sb --products "$lb/alone-$f" --classpath "$lb/alone-$f:$od/ap:$SL" "$lb/b/$f.scala" >> "$od/log" 2>&1 || { ok=0; detail="$detail$n, $f alone: the build failed"$'\n'; }
          same "$f alone" "$lb/bp" "$lb/alone-$f"
        done
        cp -R "$lb/bp" "$lb/removed"
        "$teq" compiler build --target jvm --products "$lb/removed" --removed "$lb/b/A.scala" >> "$od/log" 2>&1 || { ok=0; detail="${detail}$n: the removal failed"$'\n'; }
        sb --products "$lb/removed-clean" --classpath "$lb/removed-clean:$od/ap:$SL" "$lb/b/Z.scala" >> "$od/log" 2>&1
        runs removed "$lb/removed"
        same removed "$lb/removed-clean" "$lb/removed"
        cp -R "$lb/bp" "$lb/edited"
        first "$n" "$pkg" "$ao" "$zo" null
        sb --products "$lb/edited" --classpath "$lb/edited:$od/ap:$SL" "$lb/b/A.scala" >> "$od/log" 2>&1 || { ok=0; detail="${detail}$n: the edit's build failed"$'\n'; }
        sb --products "$lb/edited-clean" --classpath "$lb/edited-clean:$od/ap:$SL" "$lb/b/A.scala" "$lb/b/Z.scala" >> "$od/log" 2>&1
        runs edited "$lb/edited"
        same edited "$lb/edited-clean" "$lb/edited"
        first "$n" "$pkg" "$ao" "$zo"
        sb --products "$lb/added" --classpath "$lb/added:$od/ap:$SL" "$lb/b/Z.scala" >> "$od/log" 2>&1 || { ok=0; detail="${detail}$n: Z alone failed"$'\n'; }
        sb --products "$lb/added" --classpath "$lb/added:$od/ap:$SL" "$lb/b/A.scala" >> "$od/log" 2>&1 || { ok=0; detail="${detail}$n: A added failed"$'\n'; }
        runs added "$lb/added"
        same added "$lb/bp" "$lb/added"
        [ "$n" = plain ] || continue
        # A directory written before `uses`: each shared class among the runtime's classes of every source
        # that holds or uses it, no holder (`adopt_std_uses`). The first source built again, then removed.
        cp -R "$lb/bp" "$lb/legacy"
        legacy "$lb/legacy"
        runs legacy "$lb/legacy"
        sb --products "$lb/legacy" --classpath "$lb/legacy:$od/ap:$SL" "$lb/b/A.scala" >> "$od/log" 2>&1 || { ok=0; detail="${detail}$n: A over the older directory failed"$'\n'; }
        runs "legacy, A again" "$lb/legacy"
        "$teq" compiler build --target jvm --products "$lb/legacy" --removed "$lb/b/A.scala" >> "$od/log" 2>&1 || { ok=0; detail="${detail}$n: the removal from the older directory failed"$'\n'; }
        runs "legacy, A removed" "$lb/legacy"
        named "legacy, A removed" "$lb/legacy"
        # Both sources built again over it: a clean build's directory.
        cp -R "$lb/bp" "$lb/legacy-both"
        legacy "$lb/legacy-both"
        for f in A Z; do
          sb --products "$lb/legacy-both" --classpath "$lb/legacy-both:$od/ap:$SL" "$lb/b/$f.scala" >> "$od/log" 2>&1 || { ok=0; detail="${detail}$n: $f over the older directory failed"$'\n'; }
        done
        same "legacy, both again" "$lb/bp" "$lb/legacy-both"
      done
    elif [ $ok = 1 ]; then
      ok=0
      detail="no scala-cli or java for the consumer"
    fi
    result own-shared subset $ok "$detail"
  fi
  # A member of a quote's copy whose signature names a type of `scala.quoted` runs later as any other
  # (`runs_later`): the copy's uncalled `bonus(Expr[Int])` is in b's products and in the whole build's,
  # and a later caller finds it and invokes it over each (through a method handle's argument list).
  if piece_has quoted-member; then
    piece_ran quoted-member
    qd=$out/quoted-member
    mkdir -p "$qd/a" "$qd/b" "$qd/d"
    printf 'package qma\nimport scala.quoted.*\nobject Mac:\n  inline def make: AnyRef = ${ impl }\n  def impl(using Quotes): Expr[AnyRef] =\n    %s{ new Object { def bonus(x: Expr[Int]): Int = 16 } }\n' "'" > "$qd/a/Mac.scala"
    printf 'package qmb\nobject Use:\n  val value: AnyRef = qma.Mac.make\n' > "$qd/b/Use.scala"
    printf 'package qmd\n@main def later(): Unit =\n  val bonus = qmb.Use.value.getClass.getDeclaredMethod("bonus", classOf[scala.quoted.Expr[?]])\n  val args = new java.util.ArrayList[AnyRef]()\n  args.add(qmb.Use.value)\n  args.add(null)\n  println(java.lang.invoke.MethodHandles.lookup().unreflect(bonus).invokeWithArguments(args))\n' > "$qd/d/Later.scala"
    ok=1
    detail=""
    qb() { "$teq" compiler build --target jvm --sourceroot "$qd" "$@" >> "$qd/log" 2>&1; }
    : > "$qd/log"
    qb --products "$qd/ap" --classpath "$SL" "$qd/a/Mac.scala" || { ok=0; detail="${detail}a's build failed"$'\n'; }
    qb --products "$qd/bp" --classpath "$qd/ap:$SL" "$qd/b/Use.scala" || { ok=0; detail="${detail}b's build failed"$'\n'; }
    qb --products "$qd/dp" --classpath "$qd/bp:$qd/ap:$SL" "$qd/d/Later.scala" || { ok=0; detail="${detail}the caller's build failed"$'\n'; }
    qb --products "$qd/whole" --classpath "$SL" "$qd/a/Mac.scala" "$qd/b/Use.scala" "$qd/d/Later.scala" || { ok=0; detail="${detail}the whole build failed"$'\n'; }
    if [ $ok = 1 ] && [ $have_java = 1 ]; then
      for cp in "split:$qd/dp:$qd/bp:$qd/ap" "whole:$qd/whole"; do
        got=$(timeout 60 java -XX:-UsePerfData -cp "${cp#*:}:$SL" qmd.later 2>&1)
        [ "$got" = 16 ] || { ok=0; detail="$detail${cp%%:*}: the caller printed $(head -2 <<< "$got")"$'\n'; }
      done
    elif [ $ok = 1 ]; then
      ok=0
      detail="no java for the caller"
    fi
    result quoted-member members $ok "$detail"
  fi
fi
# The programs of tests/split as two modules (tests/modules/split-programs.txt), on JavaScript:
# the upstream's Scala.js products, the downstream built whole and over them.
if [ -n "$every_case" ] || [ -n "$SPLIT_PROGRAMS" ]; then
  while read -r prog upfiles; do
    case "$prog" in ''|'#'*) continue ;; esac
    piece_has "split-$prog" || continue
    piece_ran "split-$prog" || continue
    sdir=tests/split/$prog
    name=split-$prog
    ups=()
    downs=()
    while IFS= read -r f; do
      if [[ " $upfiles " == *" $(basename "$f") "* ]]; then ups+=("$f"); else downs+=("$f"); fi
    done < <(sources "$sdir")
    # The program's own flags (`// teq:`), of its split output.
    split_flags=$(grep -h -o '^// teq: .*' "$sdir"/*.scala 2> /dev/null | head -1 | sed 's|^// teq: ||')
    flags=""
    expected=$(cat "tests/split/$prog.expected")
    mkdir -p "$out/$name"
    if ! "$teq" compiler check --products "$out/$name/up" --sourceroot "$sdir" "${ups[@]}" > "$out/$name.up.log" 2>&1; then
      result "$name" build 0 "$(cat "$out/$name.up.log")"
      continue
    fi
    ok=1
    detail=""
    "$teq" compiler build --sourceroot "$sdir" $flags "${ups[@]}" "${downs[@]}" -o "$out/$name/whole.js" > "$out/$name.whole.log" 2>&1 || { ok=0; detail="whole: $(cat "$out/$name.whole.log")"; }
    "$teq" compiler build --sourceroot "$sdir" $flags --classpath "$out/$name/up" "${downs[@]}" -o "$out/$name/prod.js" > "$out/$name.prod.log" 2>&1 || { ok=0; detail="$detail"$'\n'"products: $(cat "$out/$name.prod.log")"; }
    if [ $ok = 1 ]; then
      for b in whole prod; do
        got=$(cd "$out/$name" && timeout 60 node "$b.js" 2>&1)
        [ "$got" = "$expected" ] || { ok=0; detail="$detail"$'\n'"$b: $got"$'\n'"expected: $expected"; }
      done
    fi
    result "$name" js-run $ok "$detail"
    [ $ok = 1 ] || continue
    whole_i=$(timeout 60 "$teq" interp --sourceroot "$sdir" $flags "${ups[@]}" "${downs[@]}" 2>&1)
    whole_c=$?
    prod_i=$(timeout 60 "$teq" interp --sourceroot "$sdir" $flags --classpath "$out/$name/up" "${downs[@]}" 2>&1)
    prod_c=$?
    whole_i=$(output_without_summary "$whole_i")
    prod_i=$(output_without_summary "$prod_i")
    ok=1
    [ "$whole_i" = "$prod_i" ] && [ "$whole_i" = "$expected" ] && [ $whole_c = 0 ] && [ $prod_c = 0 ] || ok=0
    result "$name" interp-run $ok "whole (exit $whole_c): $whole_i"$'\n'"products (exit $prod_c): $prod_i"$'\n'"expected: $expected"
    ok=1
    detail=""
    cmp -s "$out/$name/whole.js" "$out/$name/prod.js" || { ok=0; detail="one file: $(diff "$out/$name/whole.js" "$out/$name/prod.js" | head -8)"; }
    v=0
    for vflags in "--release" "--split $split_flags" "--release --split $split_flags"; do
      v=$((v + 1))
      case "$vflags" in
        *--split*) wo=(${vflags/--split/--split $out/$name/whole-$v}); po=(${vflags/--split/--split $out/$name/prod-$v}) ;;
        *) wo=($vflags -o $out/$name/whole-$v.js); po=($vflags -o $out/$name/prod-$v.js) ;;
      esac
      "$teq" compiler build --sourceroot "$sdir" $flags "${wo[@]}" "${ups[@]}" "${downs[@]}" > /dev/null 2>&1
      "$teq" compiler build --sourceroot "$sdir" $flags "${po[@]}" --classpath "$out/$name/up" "${downs[@]}" > /dev/null 2>&1
      if [ -d "$out/$name/whole-$v" ]; then
        diff -r "$out/$name/whole-$v" "$out/$name/prod-$v" > "$out/$name.bundle-$v.diff" 2>&1 || { ok=0; detail="$detail"$'\n'"$vflags: $(head -8 "$out/$name.bundle-$v.diff")"; }
      else
        cmp -s "$out/$name/whole-$v.js" "$out/$name/prod-$v.js" || { ok=0; detail="$detail"$'\n'"$vflags: $(diff "$out/$name/whole-$v.js" "$out/$name/prod-$v.js" | head -8)"; }
      fi
    done
    result "$name" bundle $ok "$detail"
    # inits: the upstream's bodies against its manifest's.
    printf 'package harnessinits\n' > "$out/$name/inits.scala"
    TEQ_PRODUCT_INITS="$out/$name/inits.txt" "$teq" compiler check --sourceroot "$sdir" --classpath "$out/$name/up" "$out/$name/inits.scala" > /dev/null 2>&1
    derived=$(awk -F'\t' '{ print $2 }' "$out/$name/inits.txt" 2> /dev/null | LC_ALL=C sort)
    listed=$(python3 -c 'import json, sys; print("\n".join(sorted(i for e in json.load(open(sys.argv[1]))["products"] for i in e["inits"])))' "$out/$name/up/teq-products.json" | LC_ALL=C sort)
    [ "$derived" = "$listed" ] && ok=1 || ok=0
    result "$name" inits $ok "the bodies give [$(echo $derived)], the manifest lists [$(echo $listed)]"
  done < tests/modules/split-programs.txt
fi
# The reads of every case's pickles, in one JVM (tests/support/gate-reader.sh).
if [ $have_scalac = 1 ] && [ -s "$out/fromtasty.jobs" ]; then
  . tests/support/gate-reader.sh
  reader=$(gate_reader "$out/reader" 2> "$out/fromtasty.err") &&
    (cd "$out" && timeout 300 java -XX:-UsePerfData -cp "$reader" gate fromtasty.jobs > fromtasty.out 2>> fromtasty.err)
  while IFS=$'\t' read -r _ job _; do
    jcase=${job%% *}
    jcheck=${job#* }
    if grep -qxF "ok $job" "$out/fromtasty.out"; then
      result "$jcase" "$jcheck" 1 ""
    elif is_known "$jcase" "$jcheck" || is_deferred "$jcase" "$jcheck"; then
      result "$jcase" "$jcheck" 0 "$(awk -v j="FAIL $job" '$0 == j { on = 1; next } /^(ok|FAIL) / { on = 0 } on' "$out/fromtasty.out")"
      pending_listed "$jcase" || pending_known "$jcase" "$(grep -qE "^$jcase $jcheck " "$known" && echo known || echo deferred) $jcheck: $(cat "$known" "$deferred" | grep -m1 "^$jcase $jcheck " | sed 's/^[^ ]* [^ ]* *//')"
    else
      detail=$(awk -v j="FAIL $job" '$0 == j { on = 1; next } /^(ok|FAIL) / { on = 0 } on' "$out/fromtasty.out")
      [ -n "$detail" ] || detail="no answer from the reader of scalac: $(grep -v hint "$out/fromtasty.err" | head -3)"
      # a case on the list of those expected to fail fails here unprinted and uncounted, as its own checks do
      if pending_listed "$jcase"; then
        pending_fail "$jcase" "$jcheck"
      else
        failed_before=$fail
        result "$jcase" "$jcheck" 0 "$detail"
        [ $fail = $failed_before ] || pending_fail "$jcase" "$jcheck"
      fi
    fi
  done < "$out/fromtasty.jobs"
fi
note=""
if [ $skipped -gt 0 ]; then
  note=" (incomplete validation: no scala-cli, so scalac checked none of $skipped cases)"
  fail=$((fail + 1))
fi
# a line of known.txt or deferred.txt whose check passes now: the run's failure, or under --update the line goes
fail=$((fail + stale))
if [ -s "$out/results/lists-off.txt" ]; then
  for list in "$known" "$deferred"; do
    awk -v list="$list" 'NR == FNR { if ($1 == list) off[$2 " " $3] = 1; next } !(($1 " " $2) in off)' "$out/results/lists-off.txt" "$list" > "$list.next" && mv "$list.next" "$list"
  done
  echo "modules: $(wc -l < "$out/results/lists-off.txt" | tr -d ' ') listed checks that pass now taken out of $known and $deferred"
fi
# an unlisted failure is counted above, once; a listed case that passes now is the run's failure where there is no other
pending_end || [ $fail -gt 0 ] || fail=1
echo "modules: $pass passed, $fail failed, $known_count known departures, $deferred_count deferred; scalac typed $scalac_ok modules and refused $scalac_refused misuses as expected$note"
pieces_end $((fail > 0)) passed=$pass failed=$((fail - (skipped > 0))) known=$known_count deferred=$deferred_count \
  typed=$scalac_ok refused=$scalac_refused skipped=$skipped any:scalac-missing=$((skipped > 0))
[ $fail -eq 0 ]
