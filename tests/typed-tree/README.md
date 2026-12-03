# The typed tree's dump

`run.sh --sample` is the gate's line: the plants, each kind of them counted and every kind required; the table of
roots (`roots.py` against `roots.tsv`); every record of the suite's programs (`programs/`) and cells (`cells/`) held
byte for byte to `expected.txt`, the review's pairs held apart in every mode; and each program's products the same
with the dump asked for as without it. Each record and each comparison is a test the run reports through
`tests/support/pending.py`, which holds it to the suite's board list (`tests/board/suites/typed-tree.tsv`, written by
`--update`): the list proves the suite's directories run (`tests/support/dirs_read.py`). `run.sh --whole`
(`tests/all.sh typed-tree`) adds the legs over `tests/cases`. `run.sh --write-expected` writes `expected.txt` from the
compiler's records and the digests of the lines `workers.tsv` lists; nothing else writes either. `run.py`'s header
says what each run holds and what fails it.

The dump is asked for with `--typed-tree=<file|->` and, for one record a node in the place of the indented tree,
`--typed-tree-format=nodes`, on `teq compiler build`, `teq compiler check` and `teq interp`. `teq compiler watch`,
`teq compiler fix`, `teq lsp`, `teq tasty`, `teq classfile` and `teq nir` refuse both by name, and so does a
command that takes them beside `--dump-defs` or as a products run with no source (the `refused-` cells). It is
written once the typer has run and the build has no error, before the interpreter, the pickles and the back ends
read the program: a program that does not type has no dump. It reads the program and makes nothing: a type is
printed as it is held, an instantiated inference variable by its instance.

## The roots

The dump prints the roots of one list (`Worker::dump_roots`), each read as held:

- the program's units in the run's order of them, each with the package its clause names (`Worker::file_pkgs`; a
  packaging block, `package a { ... }`, is a unit of its own), and under each its definitions by their place;
- a function's defaults and body, a local function's as a function of its own;
- a class's: the statements before its parent's arguments and those arguments, the arguments a Java-style enum's
  constructor adds, its constructor's defaults, its initialisers in their order (a field's, a statement, an ancestor
  trait's call with its prelude and its arguments), and its constant vals' literals; a local class's as one class of
  its own;
- the top-level vals, under the module of their file and package (`<file>$package`);
- an inline method's definition (`Worker::inline_definitions`), typed once at its definition: its defaults, its
  default getters' own trees (`Worker::val_init`, through `Worker::getters`), its body, the trees of the names its
  blocks bind to a value's member, and the classes it makes, their roots and their methods named (each printed as
  the function it is, or `no body`);
- an annotation's tree as typed, in a build that captures it;
- after the units, each quote (its body, its holes, its types and its `Quotes`) and quote pattern, by its number,
  which no file holds.

A member is printed by its whole owner path: its packages and its enclosing classes (`a.X.f`, `java.lang.Exception`).
A local's and a local class's owner is not held (`Owner::Local`): they are printed by their definition's place,
`name(file:line:col)`, and a local of a body read from a library's products by `name(elsewhere)`.

`roots.py` lists from the source every field of the program that holds an expression, with how often each consumer
(the pickle writer, the JavaScript emitter, the JVM back end, the interpreter, the inliner) reads a field of that
name, and holds each one a consumer reads to a line of `roots.tsv`: a root (its labels named), a part of a node or
root, expressions the program holds that no root reaches (`unreached`: there the dump prints less than the program
holds), a record on printed nodes the dump does not print (`record`), or no record of the program when the dump runs
(`not held`), each with what it is. A field without a line fails the run, and so does a root's label that starts no
line of any record of the suite (`cells/Roots.scala` and `cells/JavaEnum.scala` hold the roots no other program
does). And every initialiser
`Worker::val_init` holds of the program's files is a node the dump printed, or the dump fails (`LOST`, its message
`the typed tree's dump printed less than the program holds`) and writes nothing: over the 3656 one-file programs of
`tests/cases` in a check at one worker and at eight, and over 719 of them by a JVM build with products, none fails
(3 December 2026).

## The modes each leg builds in

- The records: a JVM build with products (`teq compiler build --target jvm --products`, which types against
  scala-library and records each node's type and span), in both forms, and a check (`teq compiler check`, which
  types against the lean std and records neither: the tree the JavaScript emitter receives), the tree form. A cell
  of `cells/` names its own (`run.py`'s `CELLS`): `Js` is a Scala.js program, a check alone; the review's pairs
  (`GuardOne` and `GuardTwo`: a catch's guard; `OwnerOne` and `OwnerTwo`: a member's packages; `RetainedOne` and
  `RetainedTwo`: a retained inline body) are recorded in every mode of `MODES`, and each pair's two records must
  differ in each (`TopValOne` and `TopValTwo`: a top-level val's initialiser; `QuoteOne` and `QuoteTwo`: a quote's
  body, the same). Every other file of `cells/` is a cell with the programs' records, but the inputs `SUPPORT` names
  (`Client` and `lib/L`, the two modules; `TypeError`).
- The products with and without the dump: a JVM build's and a Scala.js module's check build's (`compiler check
  --products`), both made.
- One worker and eight (`--whole`): the first 300 one-file programs of `tests/cases` by a JVM build with products
  and by a JavaScript build (`-o`), with no flags of their own; every one-file program of `tests/cases` by a check,
  each with its own `// teq:` flags as `tests/run.sh` gives them, held to `workers.tsv`; the suite's own programs in
  their first record's mode.
- No panic (`--whole`): the first 300 in a check, a JavaScript build, a JVM build with products and the
  interpreter. A panic is an exit of 101, an exit of 134 (an abort's status, as a wrapper relays it) or a process
  ended by a signal (an abort, a segmentation fault), told before the dump is read: a whole dump written before a
  signal is no run that ended well.

A program of these legs that does not build, or an interpreted program that exits otherwise than 0, fails as the
same run without the dump: its exit and its diagnostics are the compiler's own, or the program's. Those of the first
300 are their mode's own, not the dump's. A JVM build with products gives no case its own inputs (its `// teq:`
flags, its `// jars:` jars): of the 300, five do not type (and_base_override_through_instances,
and_base_three_instances, applied_member_declared_variance, approx_store_application_agree,
arity_class_names_found), two lack their jars (bson_macros, bson_opaque_list_handler), and anon_js_object_undefined,
a Scala.js program, is refused by the JVM build after its dump at one worker and before it at eight. A program typed
against another standard library, or under other flags, is another typed program. The corpus absent, or holding
fewer than the 300 the legs take, and `workers.tsv` absent are red: a leg over no program is no pass.

## The check at one worker and at eight

A check's typed program depends on the number of workers for the programs `workers.tsv` lists, by the mechanisms it
names. A listed difference is satisfied by that difference alone. A line of one form holds the digest of the dump at
one worker and of the dump at eight, and the run is red where the two dumps are equal (the difference is gone) or
where either is not the line's.

Where which dump eight workers make follows the schedule, the line is of more than one form (`schedule:` and each
form's digest with the number of runs that made it); the one-worker dump may be one of them. Such a line is written
by the census alone (`run.py --census <programs>`), never by hand and never by a check run: batches of 300 runs at
eight workers, the first 100 of each under `TEQ_SHAKE` (a seed a run), until two batches in a row add no form, ten at
most, each batch printed. A program whose only form is its one-worker dump has no difference, and its line goes. The
census's record of each line's batches stands in `census.tsv`, sealed by its own digest; the line's counts are the
record's totals, and a count edited by hand is red. A run whose dump at eight is none of its line's forms is red: in
a hosted run such a red is read (its dump kept) and entered by a census, not rerun until green. Every run prints the
number of these lines and the mechanism they name, which grows only by a census. Each names that mechanism, an inline
definition a worker's expansion needs before the definition's record is held, typed again by that worker: the
program then holds the functions of each typing (its local functions, its classes' methods), and which typing a run
keeps is a race at more than one worker. Dotty types an inline definition once (`PrepareInlineable`'s one tree) and
every expansion reads that tree. The part that builds that mechanism runs the census at its own landing, and these
lines go by it. On 3 December 2026 the census over the sixteen programs of that mechanism (900 to 1,500 runs each)
wrote eleven lines of more than one form, the one-worker dump among each line's forms in from 1 to 76 of its runs,
and five lines of one form.

## What the dump does not print

- Whether its print changed an entry in place: each run reads the type store's and the variable table's lengths before
  the print and after, which shows that nothing was added, not that nothing was changed.
- A position in a file the build does not hold: a local of an inline body read from a library's products is
  `name(elsewhere)` and its nodes' spans `elsewhere`.
- A local's and a local class's owner, which the program does not hold: their definition's place stands for it.
- Which block declares a local class: the class is one class of its own (`Program::block_classes` says which block;
  the statement lists to come put it there).
- The expressions `roots.tsv` names `unreached`, which the program holds and a consumer writes and no root reaches:
  a capture's evidence and receivers that scalac's pickle writes, an inline call's and a replaced call's receivers and
  arguments, a node's folded path, an inline expansion's replaced call.
- The records `roots.tsv` names `record`, on nodes the dump prints: the inline definitions' marks of their nodes and
  the types they keep for them (a check prints `<no type>` where the record holds one), a capture's type arguments
  and wrappers, the forward-reference check's notes, which block declares which classes.
- `Super`'s and `Cast`'s payload: the variant alone (`Super`'s target, `Cast`'s operation) and the type cast to.
- An equality pattern's expression (`== <expr>`) and an `Unapply`'s call: the member and its inner pattern.
- `Default`'s receiver bit: the default's member and number alone.
- Patterns as nodes: a pattern is a summary (`case x: Int`), with no type or span of its own.
- In the records form, the edges' labels (`receiver`, `function`, `result`, `scrutinee`): a record names its parent.
- An anonymous class's methods as its own: each is a function of the program, printed as one.
- A local function's body in its block: its definition is a function of its own (`local def f (its body apart)`).
- An applied inference variable's application, reduced: its instance is printed applied to the arguments as held
  (`List[Int]`, `([X] =>> F[X])[Int]`, `Any[Int]`). And the printer's choices that read a part of a type before
  printing it (a function's argument in parentheses, a named tuple, refinements flattened, a bound left out as
  `Nothing` or `Any`) read the part as held, not through an instantiated variable; under `--semantic-types` a bound
  is left out where it is `Nothing` or `Any` itself, not where it is so canonically.

## The count of inference variables

The dump's last line counts the nodes whose recorded type still holds an inference variable after typing: those
whose variables are all instantiated (their instances followed), and those holding one still open, by kind. A check
records no type, so its counts are none. On 3 December 2026, the 293 dumps of the first 300 by a JVM build with
products hold 584 such nodes, every variable instantiated and none open (SeqLit 277, CallMethod 129, New 86, Js 30,
CallStatic 21, Lambda 18, Block 11, NewVia 6, Field 3, Local 3); `cells/Vars.scala` holds one.
