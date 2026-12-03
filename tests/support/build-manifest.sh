# Sourced by tests/gate-shard.sh and tests/gate-compare.sh, from a tree's root: the one way the timing lines build a
# teq binary and the identity they compare builds by. The configuration is fixed: `cargo build --release` into the
# tree's own target directory, whatever CARGO_TARGET_DIR says, for the host, with no flags from the environment; an
# environment that would change what cargo builds is refused rather than recorded. A manifest names what is left
# to differ between two machines, the toolchain and the cargo configuration from outside the tree (the tree's own
# .cargo/config.toml is part of its sources, so a branch that changes it is compared as it builds).
#   build_teq <tree> <revision>        builds <tree>/target/release/teq stamped with <revision> and checks that the
#                                      executable names it and is a plain build; the build's output on stdout
#   manifest <tree> <revision>          prints the manifest of that build: its source, the key of the tree's own
#                                      compiler inputs as built (tests/support/compiler_inputs.py key-tree: from the
#                                      bytes, so a tree with an input edited is another source), the toolchain, the binary's
#                                      digest and what it needs of a machine to run (its libraries, the newest
#                                      glibc symbol it links)
#   same_build <manifest> <manifest>   whether two manifests agree on everything but the revision and the source
#   source_key_ok <key>                whether <key> is a sources key (compiler_inputs.py's twelve hex digits); why not
#                                      on stdout. Every reader of a key asks it before any build is looked at: a key
#                                      not read (python3 that cannot start, a link under an input) holds no build
#   of_sources <manifest> <source hash>  whether the manifest's build is of a tree whose inputs are those sources (a
#                                      revision's, `sources`); why not on stdout
#   received <dir> <revision> <source hash> <digest>  whether <dir>/teq, shipped from the build <dir>/manifest
#                                      describes, is that build of <revision> with that digest and runs here as a
#                                      plain build naming <revision>; why not on stdout
#   toolchain_key <tree>               the toolchain and configuration part of an artifact's key under ~/teq-bin
#   toolchain_lines <tree>             the toolchain and configuration lines of a manifest made for <tree> here (rustc,
#                                      cargo, target, config), to hold a build's manifest to this machine's toolchain
#   kept_proof <dir> <source hash> <repository>  whether <dir>, a kept build (teq and its manifest), is a build of those
#                                      sources: its manifest's source is the hash; its digest and kind are its
#                                      manifest's; it runs here as a plain build naming the revision its manifest names;
#                                      that revision is known to <repository> and its compiler inputs there are the hash.
#                                      The revision on stdout, else why not
build_env_problem() {
  env | grep -E '^(RUSTFLAGS|RUSTDOCFLAGS|RUSTC|RUSTC_WRAPPER|RUSTC_WORKSPACE_WRAPPER|CARGO_ENCODED_RUSTFLAGS|CARGO_INCREMENTAL|CARGO_BUILD_[A-Z0-9_]*|CARGO_PROFILE_[A-Z0-9_]*|CARGO_TARGET_[A-Z0-9_]*|CARGO_UNSTABLE_[A-Z0-9_]*)=' |
    cut -d= -f1 | grep -v -x CARGO_TARGET_DIR | tr '\n' ' '
}
# cargo_config <tree>: the cargo configuration files cargo reads for the tree from outside it, each with its contents.
cargo_config() {
  local d
  d=$(cd "$1" && pwd)
  d=$(dirname "$d")
  while :; do
    for f in "$d/.cargo/config.toml" "$d/.cargo/config"; do [ -f "$f" ] && { echo "== $f"; cat "$f"; }; done
    [ "$d" = / ] && break
    d=$(dirname "$d")
  done
  for f in "${CARGO_HOME:-$HOME/.cargo}/config.toml" "${CARGO_HOME:-$HOME/.cargo}/config"; do [ -f "$f" ] && { echo "== $f"; cat "$f"; }; done
}
config_hash() {
  local c
  c=$(cargo_config "$1")
  [ -n "$c" ] && echo "$c" | sha256sum | cut -c1-12 || echo none
}
build_teq() {
  local tree=$1 rev=$2 problem v
  problem=$(build_env_problem)
  [ -z "$problem" ] || { echo "refused: the environment sets $problem, which would change the build"; return 1; }
  (cd "$tree" && TEQ_REVISION=$rev timeout 1500 cargo build --release --target-dir "$PWD/target" 2>&1) || return 1
  v=$("$tree/target/release/teq" --version 2> /dev/null)
  [ "$(echo "$v" | awk '{print $3}')" = "$rev" ] && [ -z "$(echo "$v" | awk '{print $4}')" ] ||
    { echo "refused: $tree/target/release/teq is ${v:-no build}, not a plain build of $rev"; return 1; }
}
manifest() {
  local src
  src=$(python3 "$(dirname "${BASH_SOURCE[0]}")/compiler_inputs.py" key-tree "$1") && source_key_ok "$src" > /dev/null ||
    { echo "manifest: the compiler inputs of $1 were not read (tests/support/compiler_inputs.py key-tree)" >&2; return 1; }
  echo "revision $2"
  echo "source $src"
  toolchain_lines "$1" | sed -n '1,3p'
  echo "profile release, the tree's target directory"
  echo "kind plain"
  echo "flags none"
  toolchain_lines "$1" | sed -n '4p'
  echo "sha256 $(sha256sum "$1/target/release/teq" | cut -d' ' -f1)"
  echo "needs $(ldd "$1/target/release/teq" 2> /dev/null | awk '{print $1}' | LC_ALL=C sort | tr '\n' ' ')glibc $(objdump -T "$1/target/release/teq" 2> /dev/null | grep -o 'GLIBC_[0-9.]*' | sort -u -V | tail -1 | sed 's/GLIBC_//')"
  echo "built $(date -u +%Y-%m-%dT%H:%MZ) on $(hostname)"
}
toolchain_lines() {
  local v
  v=$(cd "$1" && rustc -vV)
  echo "rustc $(echo "$v" | sed -n 's/^release: //p') $(echo "$v" | sed -n 's/^commit-hash: //p') LLVM $(echo "$v" | sed -n 's/^LLVM version: //p')"
  echo "cargo $(cd "$1" && cargo -V)"
  echo "target $(echo "$v" | sed -n 's/^host: //p')"
  echo "config $(config_hash "$1")"
}
same_build() {
  [ "$(grep -E '^(rustc|cargo|target|profile|kind|flags|config) ' "$1")" = "$(grep -E '^(rustc|cargo|target|profile|kind|flags|config) ' "$2")" ]
}
source_key_ok() {
  [[ $1 =~ ^[0-9a-f]{12}$ ]] || { echo "no sources key to hold a build to: '$1' (the compiler inputs' key was not read)"; return 1; }
}
of_sources() {
  source_key_ok "$2" || return 1
  grep -q -x "source $2" "$1" ||
    { echo "the tree built is not of the sources $2: its compiler inputs' key is $(sed -n 's/^source //p' "$1") (tests/support/compiler_inputs.py)"; return 1; }
}
received() {
  local v
  [ -x "$1/teq" ] && [ -f "$1/manifest" ] || { echo "no binary or no manifest in $1"; return 1; }
  source_key_ok "$3" || return 1
  [ "$(sha256sum "$1/teq" | cut -d' ' -f1)" = "$4" ] || { echo "its digest is not the builder's $4"; return 1; }
  grep -q -x "sha256 $4" "$1/manifest" && grep -q -x "revision $2" "$1/manifest" && grep -q -x "source $3" "$1/manifest" ||
    { echo "its manifest is not the build of $2 ($3) with the digest $4"; return 1; }
  v=$("$1/teq" --version 2>&1 | head -1)
  [ "$(echo "$v" | awk '{print $3}')" = "$2" ] && [ -z "$(echo "$v" | awk '{print $4}')" ] ||
    { echo "it does not run here as a plain build of $2: ${v:-no output} (this machine: $(ldd --version 2>&1 | head -1))"; return 1; }
}
kept_proof() {
  local v r full
  [ -x "$1/teq" ] && [ -f "$1/manifest" ] || { echo "no binary or no manifest in $1"; return 1; }
  of_sources "$1/manifest" "$2" || return 1
  grep -q -x "sha256 $(sha256sum "$1/teq" | cut -d' ' -f1)" "$1/manifest" || { echo "its digest is not its manifest's"; return 1; }
  grep -q -x "kind plain" "$1/manifest" || { echo "its manifest is not a plain build's"; return 1; }
  v=$("$1/teq" --version 2>&1 | head -1)
  r=$(echo "$v" | awk '{print $3}')
  [ -n "$r" ] && [ -z "$(echo "$v" | awk '{print $4}')" ] || { echo "it does not run here as a plain build: ${v:-no output}"; return 1; }
  grep -q -x "revision $r" "$1/manifest" || { echo "its manifest's revision is not the binary's, $r"; return 1; }
  full=$(git -C "$3" rev-parse --verify -q "$r^{commit}") || { echo "its revision $r is not known to the landing's repository"; return 1; }
  [ "$(cd "$3" && python3 "$(dirname "${BASH_SOURCE[0]}")/compiler_inputs.py" key "$full")" = "$2" ] ||
    { echo "its revision $r's compiler inputs are not the sources $2"; return 1; }
  echo "$r"
}
toolchain_key() {
  local v
  v=$(cd "$1" && rustc -vV)
  printf '%s-%s-plain' "$(echo "$v" | sed -n 's/^release: //p')" \
    "$(printf '%s\n%s\n%s' "$v" "$(cd "$1" && cargo -V)" "$(config_hash "$1")" | sha256sum | cut -c1-8)"
}
