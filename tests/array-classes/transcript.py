"""A cell's observation in the array table: its program's stages and the fields read at its marked use."""
from pathlib import Path

from program_observation import located, own, portable, run_stage, sha256


def stage(name, args, limit, root):
    return run_stage(name, args, limit, {"$WORK": root}, cwd=root, program=name == "program")


def build_diagnostics(report, path, root):
    return located(report, path, {"$WORK": root})


def observed(row, stages, files, root, abnormal=False):
    """A shape's stages, measured in `root`, hold its programs' builds, the pieces and then the entries, and the
    runs."""
    builds = [s for s in stages if s["stage"] in ("pieces", "entries")]
    mine = own(builds, [s for s in stages if s["stage"] == "program"], files, abnormal)
    return row | {"stages": portable(mine, root, Path.home())}


def observation(row):
    """What a row's digest covers: the program's stages and the four fields read at its marked use and its call."""
    return {"stages": row["stages"],
            "rendering": {key: row[key] for key in ("class", "descriptor", "call", "operation")}}


def digest(row):
    return sha256(observation(row))


def payload(row):
    return {key: value for key, value in row.items() if key != "stages"}
