# The extension-members table

This table holds the programs of the extension-members plan: a class's extension methods become members of their
class. The plan is owner-shared/prs/extension-members-step0/page.md. The table judges teq against scalac 3.8.4 on every
leg, and holds every verdict to a list.

```sh
tests/extension-members/run.sh                 # $TEQ, target/release/teq by default
tests/extension-members/plant.sh               # the planted reds of run.py, after a run
tests/extension-members/plant-special.sh       # the planted red of special.py, after a run
tests/extension-members/abi.sh <teq N> <teq N+1>   # the products' refusal cell
```

## The programs

`programs/<id>/` holds the programs, one directory each. Each has its `.scala` files and `sources.txt`, which says
where the program came from:
- the three outside passes over the overridden-extension part (`p1/`, `p2/`, `p3/`);
- the design read of the plan (`design/own/`);
- prs's own cells, written for the plan's conditions (`prs/`). These are the red cells of rows that had none, the
  plain-method twins, and the green cell of a NO CHANGE row.

The programs are deduplicated by shape. `gen.py` makes them into cells under `out/extension-members/cells`. A program
that is not a macro and lies in one package also gets a macro twin. In the twin, the program's `println` writes into a
buffer, a macro runs the program at compile time and returns the buffer, and the twin's main prints it. So teq's
interpreter computes what the JavaScript and JVM products print.

## The legs

**`run.py`** compiles every cell with scalac (`scalac/Multi.scala`, one JVM) and runs it on the JVM: that run is the
oracle. Then for each cell:
- teq checks it (`compiler check`);
- teq runs it in the interpreter;
- teq builds it for JavaScript, and node runs it;
- teq builds it for the JVM, and java runs it;
- a twin is built and run on JavaScript and the JVM.

Each leg is judged against scalac's run by its exit status (zero or not) and its stdout, with identity hashes read as
one word. A leg is right, a wrong value, or refused. A cell scalac refuses is judged too: teq refuses it as scalac
does, or it is a wrong acceptance.

**`special.py`** runs the cells that need legs of their own:
- `special/sjs/`: the JavaScript export cells. The oracle is Scala.js's own run (scala-cli `--js --js-mode dev
  --js-no-opt`, then node). teq's development and release builds are each run by node.
- `special/mod/`: two-module cells. The oracle is scalac building both the library and the use. teq's interpreter,
  JavaScript and JVM legs run over a library scalac built, and over one teq built. scalac's use is also run over teq's
  library.
- `special/classfile/`: whether teq's JVM classes declare each probed method, against scalac's classes (javap).
- `special/diag/`: the set of (line, level, message) teq's check reports, against scalac's diagnostics.
- `special/watch/`: a kept JavaScript session (`compiler watch -o`) after an edit in another file, against a fresh
  build of the same files. The bytes must be equal, and so must node's runs.
  A wrong value's digest is of the bytes' equality and the two runs alone; `b.after` is a source of the record. The
  leg sends `build <path>` and the empty line that ends a build's paths, and awaits the build's answer before
  `quit`: a session that has not answered by then is a timeout. The leg's version is in its records' key.

## Binding and lists

- **Binding.** Every record carries a digest of what it was made from:
  - its cell's sources;
  - the files and scalac flags its `cells.tsv` line gives;
  - the oracle's identity: `scalac/Multi.scala`, which fixes scalac's version and options, and the scala-library jar on
    the class path.
  A run's record carries the digest of the compilation it ran; teq's legs carry the binary's too. In special.py, a watch
  cell's edits and a two-module cell's files are its sources, and the leg's version is in the key. A record of other
  bytes is stale: the run fails unless `--redo-stale` makes it again.
- **Verdicts.** Each leg is judged on its own build and run (no `compiler check` decides another leg).
  - `refused`: teq reported errors (exit 1 and its `N errors found` line).
  - `crashed`: teq panicked (exit 101).
  - A build that could not start, was killed or timed out, and a run that could not start, are no verdict: VOID.
  - scalac refuses only where it reported errors. An oracle that could not build otherwise (say, a dependency it could
    not fetch offline) is NOT RUN: VOID, never a refusal or a wrong acceptance.
- **JVMs.** Every JVM the runners start (`java`, `javap`, scala-cli) goes through `jvm.py`. `-XX:-UsePerfData` means no
  hsperfdata file, so no warning when two JVMs of one pid meet over one /tmp. The JVM's unified logging goes to
  stderr, so nothing a JVM writes of its own enters a recorded output. `launches.py` fails the suite on any launch
  outside the helper. jvm.py's bytes are in every record's key.
- **Membership.** Every program of `programs/` is a cell. Its entry is found in its code, with comments and strings
  left out. A program without exactly one entry is a VOID cell, named in the table, never left out.
- **Lists.** Every verdict is held to `expected.tsv` or `expected-special.tsv`. A wrong value is listed with a digest
  of what it printed, so a wrong value that changes is a deviation too. Wrong acceptances are listed by name.
- **Failure.** Any of these fails the suite:
  - a VOID;
  - a stale record;
  - a verdict the list does not hold;
  - a listed verdict the run did not give.
- **When a part turns cells,** run `run.py <teq> tree --write-expected` (and `special.py` the same way), read the
  turned lines, and commit the lists with the part.

## Plants

`run.sh` runs both plant scripts on its own run's records. Each script's last line counts the plants of each kind that
went as they must. The suite requires every kind above zero.

`plant.sh` copies three cells and their kept records into a temporary tree. `PLANT_REMAKE=1` makes the records again
with the harness under test, so the plants can run against an older harness: their own control.
- control: the copy unchanged passes;
- binding: a source changed, a stale record of a cell teq refuses, scalac's flags changed: red;
- oracle: a twin's oracle removed: red;
- judging: a wrong value changed; a wrong acceptance; a changed result of a cell teq refuses: red;
- tool: a teq that cannot start: red, VOID, no refusal; a bare `java` launch in run.py and a shell scala-cli launch
  in special.py: launches.py red;
- membership: a new cell on no list without its one entry: red, named; a program naming a decoy entry in a comment and
  a string: its one entry found.

`plant-special.sh` does the same for special.py:
- control: an export cell and a watch cell with their records unchanged pass; the watch cell made again passes;
- binding: a source changed; a watch cell's edit changed, its unchanged copy first shown green: red;
- digest: a wrong watch row, made wrong in the copy alone, its records made twice: its digest holds;
- protocol: the watch leg without the empty line after its `build`: red;
- tool: a teq that cannot start: VOID, no refusal;
- oracle: a scala-cli that cannot fetch: VOID, no wrong acceptance.

## abi.sh

`abi.sh` is the products' refusal cell. A library with class extensions is built into products by `<teq N>` and then
read by `<teq N+1>`. The second binary must refuse the products by name, rebuild them without mixing, and then run the
client right. Until the unit raises the number, `<teq N+1>` is the tree built with `TEQ_PRODUCTS_ABI_BUMP=1`, as
tests/products-abi.sh takes it. Without two binaries the script says NOT RUN.
