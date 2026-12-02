# JVM array-class observations

`run.sh --tenth` is the gate's line: the fixed sample, judged against the
record and the list. `run.sh` (`tests/all.sh array-classes`) is the whole.
After a change that moves what this compiler does for a listed cell, the
list is written again from a whole measurement and its difference read:
`run.sh --list tests/array-classes/known.tsv`. scalac's side is recorded
again only for a change to the generator or to the recorder:
`run.sh --oracle --results DIR --jobs 4 --install tests/array-classes/scalac.jsonl`,
then the list. `run.sh --oracle --results DIR --check` (add `--tenth` for
the sample) compiles with scalac and compares with the record, cell by cell.

`scalac.jsonl` holds one line per generated cell: the build result, program
exit, allocation class, marked descriptor, call reference, operation and
output that the comparison reads, and `stages`, what the compiler and the
JVM did for that one program. A cell's observation is its stages and the
four rendering fields; its digest is SHA-256 over the UTF-8 encoding of that
observation as JSON with sorted keys, ASCII escapes and no spaces between
elements.

A shape's programs are built together: the pieces, then the entries, each
again without the sources an attempt refused. A program's stages are its
own part of those builds. Its sources are `Common`, its maker, its consumer
and its entry. Its `build` stage holds how its build ended (exit 1 where one
of its sources has an error, else the exit of the last build), and every
located diagnostic in its sources, once, in source order. The streams of a
shared build and its unlocated diagnostics belong to no single program and
are left out, so a change in one program leaves the others' observations as
they are, and a program's observation is the same in the sample and in the
whole. A compiler panic, signal or timeout of a batch is attributed by
halving it: the single program that reproduces the ending takes it, with the
exit and both streams of that build, and an ending that no single program
reproduces fails the run. A program that was built has a `program` stage: its
own JVM process, with the exit returned by the OS, whether the timeout
expired, the whole stdout and the separate stderr. Program stdout includes
the class marker at its original position and the final newline when present.

A line of `known.tsv` lists one cell where this compiler departs from
scalac: its kind, scalac's code, the fields that differ, and the digests of
scalac's observation and of this compiler's. A line whose scalac digest is
not the record's, or whose other digest is not what a run observes, is
stale. A cell that is not listed is bound by its compared fields alone.

The listing stage uses the JDK's `javap` tool provider, with its listing
writer directed to a file and its error writer directed to stderr. The file
supplies the marked descriptor and operation from the consumer's class, and
the call reference from the entry's own: the one instruction by which its
`program` method calls the consumer (`invokevirtual arrmap/C000$.focus:([I)V`),
which is the declaration's descriptor as the call site names it. Pool slots,
instruction offsets and unmarked methods in that file are outside the
rendering.

`named.tsv` names the cells that other documents name, one line a name. It
is read closed against the generated set and scalac's record, its cells are
in every sample, and a run ends with how many of them read as scalac's.
`opaque_cut` is a cell of the last shape, an array whose element is an
opaque type over a value class: allocated directly outside the type's scope
and read by its length. scalac allocates an array of the value class and
declares and calls the consumer over it.

The self-test hands the table a hybrid of that cell (`hybrid_plant.py`): no
compiler in the tree erases a formal one way and allocates another, so the
hybrid is scalac's product with the consumer's one descriptor rewritten to
this compiler's in every class file that holds it, handed over where the
compiler stands. The table must be red on it and the JVM must refuse it
with `java.lang.VerifyError`. scalac's product through the same stand-in,
not rewritten, must read as scalac's recorded observation.
These two plants launch scalac for the cell's product, so they run in the
whole form (`run.sh --whole`, `run.sh --self-test`) and not in the gate's
line, which launches no scalac. The whole form alone also runs the second
plant whose compiler or JVM leaves a descendant holding both streams (each
waits its bound out: the line runs the compiler's), the runner ended by an
outer bound while its stage sleeps past it, the plants of the
normaliser's forms (another JDK frame's line, another panic thread) and the
pairs of `tests/support/stderr_plants.py`, which the cell listed with one
text of a program reads stale with the other. Each form's last line counts
every kind it runs and is refused with one of them at zero.

For scalac the diagnostic fields come from the boxed diagnostic reader. For teq
they come from the JSON-lines diagnostics file. A build outcome in that file
is distinct from a diagnostic. The structured messages retain their lines.
The batch directory prefix in a diagnostic file or message is written as
`$WORK/`. The scalac reader supplies the source file name.

The stderr normaliser is `tests/support/recorded_stderr.py`, shared with the
other tables. It replaces the batch directory followed by a slash with
`$WORK/`, and keeps every other byte but the lines an engine writes in forms
of its own, each recognised by the whole line. In every stream it leaves out
what the JVM's or node's version decides and the program does not: a frame of
a JDK module (`\tat java.base/...(...)`, a module `java --list-modules` names
on JDK 21 or 24), a frame of node's own modules
(`    at ... (node:internal/...:line:column)` or a module node 22 or 25
lists as built in), and node's closing version line where it ends node's
trace (a frame, an empty line, then `Node.js vX.Y.Z` last). In a stream that
is not a program's, in a line starting with
`thread 'name' (number) panicked at ` or
`thread 'name' (number) has overflowed its stack` it replaces that decimal
number with `<thread>`, and in the first the panic's place in the compiler's
source (`file:line:column`) with `<site>`: every change above a panic moves
its line, and the panic is its message. A line of the same look that a
program wrote is kept, so the binder sees it: an application module's frame,
`0x` and `@` data, `... N more`, `Node.js v...` outside node's trace, a
panic's line. It keeps the program's own frames, their order, ANSI escapes
and line endings. A tool's stdout is recorded as its stderr is; a program's
stdout is kept byte for byte. A stage that still names the batch directory or
the home directory fails the run: a record is the same on every machine and
under every JDK that the suite runs on.

Each stage leads a session of its own, started by the one launcher of the
tables (`bounded` in tests/support/program_observation.py). At the stage's
bound every process of the session is killed (a descendant in a process group
of its own among them; one that left the session by `setsid` is not reached),
the stage reaped and its streams read for half a second more at the most, so
a descendant that holds a stream cannot hold the cell; a program's run that
reaches its bound fails the run, and so does a session that is not empty ten
seconds after its kill, by the processes left. A runner that is ended (TERM,
INT or HUP, as an outer bound on the gate's line ends it, or an exception)
ends its running stages' sessions first, which the signal to its own group
does not reach. The launcher reads a session from `/proc` and signals each
member through a descriptor of the process: it loads on Linux alone and says
so elsewhere.

A cell is an entry with its declared pieces: `Common`, its maker and its consumer. The generator checks over every
shape it emits (`closed` in generate.py) that every file opens `package arrmap` and declares nothing outside it, that
every top-level definition is an object or a class of a name of its own, and that an entry names no program of its
shape but its own maker and consumer (by the names the generator gives makers, consumers and entries), a maker or a
consumer none. So an entry's observation is a function of the compiler and of its own pieces. The whole form
judging this compiler observes the first shape's batch (s00) again in two halves and compares each cell's
observation: `FAIL array-classes: <cell>: its observation depends on its batch`.

scalac.jsonl's header holds the digest of every input of its programs and rows (tests/support/record_inputs.py, which
reads what it needs of this table from the table's declaration, `record-inputs.json`, itself an input of this record and
of no other's), and every run verifies it first. The capture that records it is its own witness (record_inputs.Witness:
every file of the tree it opens, every file of the tree an argument of a process it starts names, every module of the
tree in which a function ran, and every module from which a function that ran names a name it imported); `--install` is
refused by name while one of them is not digested. The witness does not see what a child reads by itself: for those
files the static walk of record_inputs.py stays a required check. Two files stay undigested, the declaration's
`launcher`: run.sh and tests/support/jars.sh, which it sources; their one effect on a record is which library jar SL
names (the jar is digested by its bytes) and which driver runs (capture.py, whose modules the witness sees). So a change
to a digested file makes the record stale; making it current again is a stamping run; a stamping run observes its own
inputs.

scalac is launched through Scala CLI with `--offline -q`: the tool then prints
nothing of its own (what it looked up, its notices), so a recorded stderr is
the compiler's, and a capture needs the compiler in the coursier cache.

A capture keeps each finished shape in its results directory; repeating the
command verifies those shapes and measures only the missing ones. The last
line reports the cell count and verdict. `--check --against FILE` compares
with another record in place of the suite's.
