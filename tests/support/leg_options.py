"""The fail-closed rule's tenth plant, shared by the table tools: every leg that differs by an option is proved to
pass it. A wrapper of the binary under test fails (exit 101, teq's panic) only when its arguments carry the option and
otherwise runs the binary; under it, the option's legs must read red and every other leg as the binary alone."""
import shlex


def proof_options(legs):
    rules = {
        "--target jvm": ({"jvm"}, "has --target jvm"),
        "--std=scala-library": ({"jvm", "js-sl"}, "has --std=scala-library"),
        "--classpath": ({"jvm", "js-sl"}, "has --classpath"),
        "compiler build without --target jvm": ({"js", "js-lean", "js-sl"}, "[[ $1 == compiler && $2 == build ]] && ! has --target jvm"),
        "compiler check": ({"check"}, "[[ $1 == compiler && $2 == check ]]"),
        "interp": ({"interp"}, "[[ $1 == interp ]]"),
    }
    return {option: (targets.intersection(legs), condition)
            for option, (targets, condition) in rules.items() if targets.intersection(legs)}


def write_wrapper(directory, binary, option, condition):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "teq"
    path.write_text('''#!/usr/bin/env bash
args=("$@")
has() {
  local i
  for i in "${!args[@]}"; do
    [[ ${args[i]} == "$1" && ( $# == 1 || ${args[i+1]} == "$2" ) ]] && return 0
  done
  return 1
}
''' + f"if {condition}; then\n  echo {shlex.quote('planted: ' + option)} >&2\n  exit 101\nfi\n"
                    + f'exec {shlex.quote(str(binary))} "$@"\n')
    path.chmod(0o755)
    return path
