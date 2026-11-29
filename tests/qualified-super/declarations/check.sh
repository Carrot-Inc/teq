#!/usr/bin/env bash
# Compile the jar with scalac and the products with teq. Compare both clients to scalac's output.
set -eu
cd "$(dirname "$0")/../../.."
. tests/support/jars.sh
sl=$(jar_of scala-library)
teq=${TEQ:-./target/release/teq}
src=tests/qualified-super/declarations
mkdir -p out
work=$(mktemp -d "$PWD/out/super-declarations.XXXXXX")
trap 'rm -rf "${work:?}"' EXIT
mkdir "$work/jar"
scala-cli compile -S 3.8.4 --server=false --workspace "$work/scala-build" "$src/jar/Library.scala" -d "$work/jar"
jar cf "$work/library.jar" -C "$work/jar" .
"$teq" compiler build --target jvm --classpath "$sl" --products "$work/products" "$src/products/Library.scala"
cp="$work/products:$work/library.jar"
failed=0
client() {
  local name=$1
  shift
  for leg in jvm js interp; do
    case $leg in
      jvm)
        "$teq" compiler build --target jvm --classpath "$cp:$sl" "$@" -o "$work/$name-jvm" &&
          java -cp "$work/$name-jvm:$cp:$sl" TeqMain > "$work/output" ;;
      js)
        "$teq" compiler build --classpath "$cp" "$@" -o "$work/$name.js" &&
          node "$work/$name.js" > "$work/output" ;;
      interp)
        "$teq" interp --classpath "$cp" "$@" > "$work/output" ;;
    esac && diff -u "$src/$name/expected.txt" "$work/output" && {
      echo "pass $name/$leg"
      continue
    }
    echo "FAIL $name/$leg"
    failed=1
  done
}
client products "$src/products/Main.scala"
client inspect "$src/inspect/Main.scala" "$src/inspect/Inspect.scala"
client names "$src/names/Main.scala" "$src/names/Inspect.scala"
for leg in jvm js interp; do
  case $leg in
    jvm) args=(compiler build --target jvm --classpath "$work/library.jar:$sl" -o "$work/rendered-jvm") ;;
    js) args=(compiler build --target js --classpath "$work/library.jar" -o "$work/rendered.js") ;;
    interp) args=(interp --classpath "$work/library.jar") ;;
  esac
  status=0
  "$teq" "${args[@]}" "$src/rendered/Main.scala" > "$work/refusal" 2>&1 || status=$?
  sed -n 's/^.*: error: //p' "$work/refusal" > "$work/output"
  if [ "$status" = 1 ] && diff -u "$src/rendered/expected.txt" "$work/output"; then
    echo "pass rendered/$leg"
  else
    cat "$work/refusal"
    echo "FAIL rendered/$leg"
    failed=1
  fi
done
exit "$failed"
