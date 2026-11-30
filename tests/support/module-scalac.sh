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
