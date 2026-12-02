"""The plants of the launcher's own state (tests/support/program_observation.py): a stage inherits a soft core limit
of zero from a runner whose soft limit was its hard limit at its start (the control, the same runner with the
lowering taken out, is red by the plant's line; under a hard limit of zero no runner's stage can have another soft
limit, so there the stage's limit is verified and the plant's line says that the control is not run); a stage reaped
behind the launcher's back is ended without an error; and a process that vanishes while the waiting plants read its
status (tests/support/waiting_plant.py, `alive`) is not alive."""
import os
from pathlib import Path
import resource
import subprocess
import sys

import program_observation
import waiting_plant

KIND = "stage core limit"
REAPED = "stage reaped behind the launcher"
VANISHED = "process vanished while its status is read"
KINDS = (KIND, REAPED, VANISHED)

# A runner of its own: it loads the launcher (in the control, with the lowering taken out) and starts one stage,
# which prints its soft core limit.
RUNNER = r"""
import resource, sys
sys.path[:0] = [sys.argv[1]]
lower = resource.setrlimit
if sys.argv[2] == "control":
    resource.setrlimit = lambda *args: None
import program_observation
resource.setrlimit = lower
status, timed_out, stdout, stderr = program_observation.bounded(
    [sys.executable, "-c", "import resource; soft = resource.getrlimit(resource.RLIMIT_CORE)[0]; "
                           "print('unlimited' if soft == resource.RLIM_INFINITY else soft)"], 60)
sys.stdout.write(stdout.decode())
sys.exit(status)
"""


def stage_soft_limit(form):
    soft, hard = resource.getrlimit(resource.RLIMIT_CORE)
    resource.setrlimit(resource.RLIMIT_CORE, (hard, hard))
    try:
        status, timed_out, stdout, stderr = program_observation.bounded(
            [sys.executable, "-c", RUNNER, str(Path(__file__).resolve().parent), form], 60)
    finally:
        resource.setrlimit(resource.RLIMIT_CORE, (soft, hard))
    if status or timed_out or stderr:
        raise ValueError(f"core plant: the runner ended {status}: {stderr.decode()[-500:]}")
    return "unlimited" if hard == resource.RLIM_INFINITY else str(hard), stdout.decode().strip()


def checked(runner, limit):
    if limit != "0":
        raise ValueError(f"core plant: a stage of a runner whose core limits were {runner} at its start has a soft "
                         f"core limit of {limit}")


def plants():
    runner, limit = stage_soft_limit("plant")
    checked(runner, limit)
    if runner == "0":
        print(f"plant {KIND}: a stage's soft core limit is 0 under a runner whose hard limit is 0; the control (the "
              f"lowering taken out) is not run: under this hard limit its stage's limit is 0 too")
    else:
        try:
            checked(*stage_soft_limit("control"))
        except ValueError as refusal:
            print(f"plant {KIND}: a stage's soft core limit is 0 under a runner whose limits were {runner} at its "
                  f"start; the lowering taken out: {refusal}")
        else:
            raise ValueError("core plant: the runner without the lowering also gave its stage a soft core limit of 0")
    yield KIND
    # A stage's process reaped behind the launcher's back: its group is gone and its returncode still unset.
    proc = subprocess.Popen([sys.executable, "-c", ""], start_new_session=True)
    os.waitpid(proc.pid, 0)
    try:
        program_observation.end_stage(proc)
    except ProcessLookupError as error:
        raise ValueError(f"reaped plant: a stage reaped behind the launcher's back was not ended: {error}") from error
    print(f"plant {REAPED}: ended without an error, its group gone")
    yield REAPED

    def vanished(pid):
        raise ProcessLookupError(3, "No such process")

    try:
        still = waiting_plant.alive(os.getpid(), vanished)
    except ProcessLookupError as error:
        raise ValueError(f"vanished plant: a process gone during the read of its status was not taken as gone: "
                         f"{error}") from error
    if still:
        raise ValueError("vanished plant: a process gone during the read of its status was taken as alive")
    print(f"plant {VANISHED}: a read that finds no process behind its entry: not alive")
    yield VANISHED
