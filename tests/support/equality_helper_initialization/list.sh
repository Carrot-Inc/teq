#!/usr/bin/env bash
# The generated equality and the explicit call in Main.main. Rich equality uses the
# file module in teq and BoxesRunTime in scalac (BCodeBodyBuilder.scala 1703–1715).
set -o pipefail
standard='invokevirtual scala/runtime/jvm$package$.equal'
[ "${2:-}" != scalac ] || standard='invokestatic scala/runtime/BoxesRunTime.equals'
javap -c -p -classpath "$1" 'Main$' | awk -v standard="$standard" '
  /^  [^ ]/ { method = ($0 == "  public void main(java.lang.String[]);") }
  method && $2 ~ /^invoke/ && $6 ~ /\.(equal|equals):/ {
    call = $2 " " $6
    if (call == standard ":(Ljava/lang/Object;Ljava/lang/Object;)Z") print "standard equality"
    else print call
    calls++
  }
  END { if (calls != 2) exit 1 }'
