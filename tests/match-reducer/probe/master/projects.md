## The five projects

The design read's measurement plan pairs master and the head on the five reference projects at their pins
(`bench/<project>/pin.json`): Airstream 7bf3aee9b3fa53eaa1b48e6c778fd394ed7331da, Laminar
098433793be4e745fe9ac9a58a01fce545dc0bc2, Tyrian 10da68e3119230d01821b720c5a9fe4d841bfdf4, Indigo 6e357eef01b3381d7c45ec8d3e350a230a8736a3 and lila
c91f1d09d0f72e913a56cb5d2d8225f6c0f8e0a2. Their commands are the landing gate's project lines, each with a checkout at the
pin: `tests/gate.sh <worktree> --master <master's binary> --airstream <checkout> --only airstream-export,airstream-compile`
(and `--laminar`, `--tyrian`, `--indigo`, `--lila` with their `-export` and `-compile` lines), the probe given as the
head's binary with `TEQ_MATCH_COUNTERS=1` in the environment, each teq process's counters line summed.

None ran for this baseline: the machine that measured it holds no checkout of Airstream, Tyrian, Indigo or lila; it
holds a Laminar checkout at the pin, whose export line runs sbt with the project's overlay and the jsdom test
environment, which this baseline did not set up. The projects' pair is the port's (the design's order, step 5).
