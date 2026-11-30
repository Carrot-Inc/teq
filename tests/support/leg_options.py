"""The fail-closed rule's tenth plant, shared by the table tools: every leg that differs by an option is proved to
pass it. A wrapper of the binary under test fails (exit 101, teq's panic) only when its arguments carry the option and
otherwise runs the binary; under it, the option's leg must read red and every other leg as the binary alone."""
import shlex


def proof_options(legs):
    rules = {
        "--target jvm": ("jvm", "has --target jvm"),
        "--std=scala-library": ("jvm", "has --std=scala-library"),
        "--classpath": ("jvm", "has --classpath"),
        "compiler build without --target jvm": ("js", "[[ $1 == compiler && $2 == build ]] && ! has --target jvm"),
        "compiler check": ("check", "[[ $1 == compiler && $2 == check ]]"),
        "interp": ("interp", "[[ $1 == interp ]]"),
    }
    return {option: rule for option, rule in rules.items() if rule[0] in legs}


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
