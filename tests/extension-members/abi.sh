#!/usr/bin/env bash
# tests/extension-members/abi.sh <teq N> <teq N+1> [<work dir>]: the refusal cell of the page's condition 5. A library
# `up` whose trait declares an abstract pair of extension overloads (abi/up/Lib.scala) is built into products by
# <teq N>; <teq N+1> (the tree built with TEQ_PRODUCTS_ABI_BUMP=1, as tests/products-abi.sh takes it; after the unit,
# the unit's compiler against master's) then:
#   1 builds a client over those products: refused by name (src/products.rs's REFUSAL: "these products are of ABI"),
#     and writes nothing;
#   2 builds `up` again into the same directory (its own products): rebuilt, never mixed: the manifest its own number;
#   3 builds the client over them and runs it on the JVM: scalac's output (abi/expected.txt).
# Prints one line a step and "abi: refused, rebuilt, right" when each went as it must; exits 1 otherwise. Without two
# binaries it prints "abi: NOT RUN: two binaries of different numbers are needed" and exits 0 (a want, as the gate's
# rule reads it).
cd "$(dirname "$0")" || exit 2
# every JVM through tests/support/jvm.sh (no performance data, its own logging on stderr)
. ../support/jvm.sh
N=$1 N1=$2
SL=${COURSIER_CACHE:-$HOME/.cache/coursier/v1}/https/repo1.maven.org/maven2/org/scala-lang/scala-library/3.8.4/scala-library-3.8.4.jar
if [ -z "$N" ] || [ -z "$N1" ] || [ "$("$N" --version --verbose 2>&1 | grep -o 'products ABI [0-9]*')" = "$("$N1" --version --verbose 2>&1 | grep -o 'products ABI [0-9]*')" ]; then
  echo "abi: NOT RUN: two binaries of different numbers are needed"; exit 0
fi
W=${3:-$(mktemp -d)}
mkdir -p "$W/up"
ok=1
"$N" compiler build abi/up/Lib.scala --target jvm --classpath "$SL" --products "$W/up" > "$W/n.log" 2>&1 || { echo "abi: <teq N> could not build up: $(head -n 2 "$W/n.log")"; exit 1; }
"$N1" compiler build abi/use/Main.scala --target jvm --classpath "$W/up:$SL" -o "$W/use1.jar" > "$W/1.log" 2>&1; r=$?
if [ $r != 0 ] && grep -q 'these products are of ABI' "$W/1.log" && [ ! -e "$W/use1.jar" ]; then echo "1 refused by name: $(grep -m1 -o 'these products are of ABI [0-9]*' "$W/1.log")"; else echo "1 NOT refused (exit $r): $(head -n 1 "$W/1.log")"; ok=0; fi
"$N1" compiler build abi/up/Lib.scala --target jvm --classpath "$SL" --products "$W/up" > "$W/2.log" 2>&1; r=$?
want=$("$N1" --version --verbose 2>&1 | grep -o 'products ABI [0-9]*' | grep -o '[0-9]*$')
have=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1])).get('abi', 0))" "$W/up/teq-products.json" 2>/dev/null)
if [ $r = 0 ] && [ "$have" = "$want" ]; then echo "2 rebuilt: the manifest's number $have"; else echo "2 NOT rebuilt (exit $r, number $have, want $want)"; ok=0; fi
"$N1" compiler build abi/use/Main.scala --target jvm --classpath "$W/up:$SL" -o "$W/use3.jar" > "$W/3.log" 2>&1 && out=$(jvm_java -cp "$W/use3.jar:$W/up:$SL" Main 2>&1)
if [ "$out" = "$(cat abi/expected.txt)" ]; then echo "3 right: $(echo $out)"; else echo "3 wrong: $(echo $out) (scalac: $(cat abi/expected.txt | tr '\n' ' '))"; ok=0; fi
[ $ok = 1 ] && echo "abi: refused, rebuilt, right" || { echo "abi: FAILED"; exit 1; }
