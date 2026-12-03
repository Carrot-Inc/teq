# tests/for-map-inline: a comprehension's trailing inline `map`, held to scalac 3.8.4

dotty drops a for comprehension's trailing `map` (`DropForMap`, transform/localopt/DropForMap.scala): the
desugaring marks the call (`markTrailingMap`, ast/Desugar.scala), and where the marked `map` is an inline method the
drop reads the inline expansion's bindings (`DropForMap.transformInlined`), the receiver's statements lifted around
the call by `Inlines.liftBindings`. Each cell is a program whose output says whether the map ran and how often the
receiver's statements ran. The cells are the work order of the port of the inline expansion's bindings: the tests
that fail are tests/pending/for-map-inline.txt, each with scalac's record and teq's observation.

## The cells

- `cells.txt`: 67 cells, `<cell>/use/Main.scala`, `package fd`, entry `fd.run`. Their names say the receiver
  (`call`, `ctor`, `new`, `stable`, `gen2_*`), what the inline `map` reads (`this` alone, a member through `this`, an
  implicit member), and the nesting (`nested`, `twice`, `no_use`).
- `full/cells.txt`: four cells only the full table runs. Three are the comprehension programs of tests/cases,
  `full/<cell>/use/Main.scala` a link to `tests/cases/<cell>.scala` (one file, no copy): `for_drop_map_3_8`,
  `for_drop_map_lifted_receiver` and `for_map_inline_merge`. The fourth, `lift_bindings_shapes`, has no comprehension:
  `liftBindings`' shapes (a receiver block, an inline call's argument block, a receiver block through a type
  application, an inline call as the receiver, nested blocks), whose output is the same whether or not the statements
  are lifted, so that it guards the place of the lifted statements once they are. A cell's entry, where it is not
  `fd.run`, is its `main.txt`.

## The tests

A test is a cell at a leg and a count. The counts: `@1` (`--threads 1`), `@fork` (`TEQ_FORK=1 --threads 1`: one
worker through the forked typing and its merge), `@2`, `@4` and `@8` (`--threads <k>`). The legs:

| leg | build | run |
|---|---|---|
| interp | | `teq interp <program>` |
| js | `teq compiler build <program> -o x.js` | `node x.js` |
| js-sl | `teq compiler build <program> --std=scala-library -o x.js` | `node x.js` |
| jvm | `teq compiler build <program> --target jvm -o x.jar` | `java -XX:-UsePerfData -Xlog:disable -Xlog:all=warning:stderr -cp x.jar:<scala-library> <entry>` |

Every teq command takes the program's `// teq:` header (its `--threads` left to the count) and the count; no
`--source` is passed (a program that needs one says so in its header). A test is named `<cell>@<k>` on the interpreter and `<cell>@<k>/<leg>` on the others.

- **The gate's line**, `tests/for-map-inline.sh`: the 71 cells of both lists on the interpreter at the five
  counts, 355 tests. It is held to the list as the interpreter's piece of the table (`pending.py --partial`, with the
  table's inventory computed from both cell lists, the four legs and the five counts).
- **The full table**, `tests/for-map-inline.sh --full`: the 71 cells on the four legs at the five counts, 1,420
  tests, held to the whole list. It is out of the landing gate for its length (139 and 182 s at master's
  release on a sixteen-CPU machine at a host load of 42 to 66), runs as a job of the GitHub gate, and is a
  required check at the head of a set of landings that carries compiler source.

## What is observed, and when a test passes

The observation is the build's exit and its whole output, and the run's exit and its whole output (standard output
and error), a machine's path to the tree dropped. A test passes when every step exits 0, the build prints nothing,
and the run prints scalac's record of the cell, line for line. A failing test's note is its list line:

- `expected <scalac's output>, got <teq's output>` (lines joined by `|`), and `; the build said: <its output>` when the
  build printed anything;
- `<step> exited <n>: <first line> (its whole output's sha256 <digest>)` for a teq step (build, interp) that failed;
- `node exited <n>: <first line>` or `java exited <n>: <first line>` for a run step that failed (its frames name the
  runtime's own sources, which its version moves: the first line alone);
- `[<step> ]timed out at <bound> s`, `[<step> ]panic: <the panic's line>`, `[<step> ]signal <n>`.

A listed test that fails must fail as its line says, word for word: a changed observation in a listed place is red.

## The six rules

1. **teq's whole observation is bound**: the note above holds the run's output whole, the build's output whole, and
   for a failed teq step its whole output by digest; a listed test is held to its note.
2. **The kinds are computed from the record**: every cell's record is a run (`ok:`); a record that is a refusal, a
   crash or a failed run of scalac's fails the run before any test (the table is of programs scalac runs). The
   self-test prints the count of each kind.
3. **The headers are read**: a program's `// teq:` line gives its flags. A header this table does not read
   (`//> using`, `// jars:`, `// os:`) fails the run, named.
4. **Every option dropped once** (the self-test, every run): `TEQ_FORK=1` (int_call_this_alone forked against
   not), `--threads 2` (the same cell at two workers against the default count), and, in the full table,
   `--std=scala-library` (the product's bytes), `--target jvm` (java cannot run the build without it),
   scala-library on java's class path, and `for_drop_map_3_8`'s `--wconf any:s` (its migration warning): each drop
   must change the observation, or the run fails. One option is dropped and its drop changes nothing on these
   programs, which each run computes and prints, never counting it as proved: `--threads 1` (at the default count
   these programs observe what they do at one worker; `@1` and `@fork` are defined by it). `--source 3.8` is not
   passed (rule four: teq's default source is 3.8, as scalac 3.8.4's, so passing it proved nothing). Not dropped: `-o` (where the product goes) and the JVM's three options (they keep the JVM's
   own lines, a clash of hsperfdata files and its logging, off the observation). The three programs of tests/cases
   get their `// teq:` headers' flags alone.
5. **A green plant**: `int_stable_implicit_member`, unlisted on every leg and count, judged by the real binary on
   every leg at every count each run; a runner that fails everything fails there.
6. **The plants are counted**, each kind above zero, on the self-test's last line: the record's five plants
   (missing, malformed, duplicated, an unknown cell, scalac's failure) on each record, and a tests/cases program's
   record that is not its `.expected`; teq timing out; a wrong value on each leg; a panic and a changed record in a
   listed cell's place; the green plant's tests; each leg and count's plant (a stand-in of teq failing at that leg and
   count alone is caught there, and the same cell passes at the next count of the leg and on the next leg at the
   count); the gate's failures at eight workers alone and forked alone (and the forked one passing at `@1`); in the
   full table, a run step that misreports on each leg node or java runs; and each drop of rule 4.

## The record

scalac.tsv and full/scalac.tsv are scalac 3.8.4's runs of the cells, one compilation and run a cell
(tests/support/scalac_cells.scala `--whole`), never written by hand:

    tests/for-map-inline.sh --record

It runs scala-cli offline without a Bloop server (`scala-cli --power run --offline --server=false -S 3.8.4`), the
program's JVM with `-XX:-UsePerfData -Xlog:disable`; scala-cli's own `java -version` probe takes no option. A cell
of tests/cases is held to its `.expected` there: scalac's record must be that file, line for line.

## The list

    tests/for-map-inline.sh [--full] [--add|--update]

`--add` writes the failing tests the list lacks (the part that brings tests in), `--update` takes out the tests that
pass now; both write the board's rows (tests/board/suites/for-map-inline.tsv). A test that stops passing is never
answered by either.

## Limits, named

- The exact inferred type in the pickle is not observed: what the cells bind is a local of a `@main` method's body,
  and their observation is the output.
- A run step's failure (node, java) is bound by its first line, not whole (above).
- `for_map_inline_merge`'s header names `--threads 2`; the count decides the workers, as for every cell.
