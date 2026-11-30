#!/usr/bin/env bash
# List the descriptor of each enum constructor and those of its value classes, grouped by superclass.
for e in P Q R S; do
  own=$(javap -p -s -cp "$1" "ec.$e" | awk -v e="$e" '$0 ~ "^  [a-z ]*ec\\." e "\\(.*\\);$" {k=1; next} k && /descriptor:/ {print $2; k=0}')
  cases=$(for f in "$1"/ec/*.class; do
    c=$(basename "$f" .class)
    javap -p -s -cp "$1" "ec.$c" | awk -v e="$e" -v c="$c" '
      NR <= 2 && $0 ~ ("extends ec\\." e "( |$)") {sub_ = 1}
      sub_ && index($0, " ec." c "(") && $0 ~ /\);$/ {k=1; next}
      sub_ && k && /descriptor:/ {print $2; k=0}'
  done | sort -u | tr '\n' ' ')
  echo "$e $own | ${cases% }"
done
