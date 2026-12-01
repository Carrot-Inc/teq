#!/usr/bin/env python3
"""Forward a build leg to a receiving process with each required option dropped in turn."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


# The gate's sample of a suite drops the first option of each leg; a whole run drops every option.
SAMPLE = False


def call(tool, leg, options, stdout="", status=0, delegate=None):
    return dict(tool=tool, leg=leg, options=[list(map(str, group)) for group in options],
                stdout=stdout, status=status, delegate=str(delegate) if delegate else None)


def position(args, group):
    places = [i for i in range(len(args)) if args[i:i + len(group)] == group]
    if len(places) > 1:
        raise ValueError(f"ambiguous option in receiver arguments: {group}")
    return places[0] if places else None


def receive(step, args):
    for group in step["options"]:
        if position(args, group) is None:
            print(f"{step['leg']}: missing {' '.join(group)}")
            return 1
    return 0


def forward(directory, tool, args):
    plan = json.loads((directory / "calls.json").read_text())
    log = directory / "received.jsonl"
    index = len(log.read_text().splitlines())
    step = plan[index]
    if tool != step["tool"]:
        raise ValueError(f"expected {step['tool']} at {step['leg']}, got {tool}")
    failures = []
    for group in [None, *step.get("drop", step["options"])]:
        forwarded = args.copy()
        if group is not None:
            at = position(args, group)
            if at is None:
                raise ValueError(f"{step['leg']}: option absent before forwarding: {group}")
            del forwarded[at:at + len(group)]
        proc = subprocess.run([sys.executable, Path(__file__).resolve(), "--receive", *forwarded],
                              input=json.dumps(step), capture_output=True, text=True, timeout=10)
        reason = f"{step['leg']}: missing {' '.join(group)}" if group else ""
        if proc.returncode != int(group is not None) or proc.stdout.rstrip("\n") != reason:
            raise ValueError(f"{step['leg']}: receiver exit {proc.returncode}: {proc.stdout}{proc.stderr}")
        if group:
            failures.append(reason)
    with log.open("a") as stream:
        stream.write(json.dumps(failures) + "\n")
    if step["delegate"]:
        os.execv(step["delegate"], [step["delegate"], *args])
    sys.stdout.write(step["stdout"])
    return step["status"]


@contextmanager
def wrappers(directory, calls):
    from unittest.mock import patch
    directory.mkdir()
    if SAMPLE:
        calls = [step | {"drop": step["options"][:1]} for step in calls]
    (directory / "calls.json").write_text(json.dumps(calls))
    log = directory / "received.jsonl"
    log.write_text("")
    for tool in {step["tool"] for step in calls}:
        shutil.copy2(__file__, directory / tool)
    reasons = []
    with patch.dict(os.environ, PATH=str(directory) + os.pathsep + os.environ["PATH"]):
        yield reasons
    receipts = log.read_text().splitlines()
    if len(receipts) != len(calls):
        raise ValueError(f"received {len(receipts)} of {len(calls)} planned tool invocations")
    for line in receipts:
        reasons.extend(json.loads(line))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--receive"]:
        sys.exit(receive(json.load(sys.stdin), sys.argv[2:]))
    invoked = Path(sys.argv[0]).absolute()
    sys.exit(forward(invoked.parent, invoked.name, sys.argv[1:]))
