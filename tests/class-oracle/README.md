# The class-file oracle

`run.sh` compares every class of the cells' sources: scalac 3.8.4's classes, kept as a record, against this
compiler's (`TEQ`). Each class file is read whole by the one reader, `tests/support/class_file_rows.py`. Every
difference is named by the mechanism that changes it, or `not explained`. Each difference at master is held by a
listed line.

## The reader

`tests/support/class_file_rows.py` reads the bytes through `classdiff.ClassFile`, the tree's parser of a class file,
and keeps the following as rows:

- the class: its exact access flags, superclass, interfaces in order, and every attribute by name. That includes
  `InnerClasses`, `EnclosingMethod`, `Signature`, `SourceFile`, the nest attributes, `PermittedSubclasses`, `Record`,
  the annotations with their values, and `BootstrapMethods` (each handle's kind, owner, name, descriptor and static
  arguments). For the Scala and TASTy attributes only their presence is kept.
- each field: its exact flags and attributes.
- each method: its exact flags, its place among the methods, its attributes other than `Code`, and the ordered list
  of what its code refers to. That list holds calls, field accesses, type operations and `invokedynamic` sites with
  their bootstraps. Loads, stores, jumps and constants are not rows.

An attribute of a kind the reader does not know becomes a row `["cannot read", length]`. A second member with the
same name and descriptor is kept as `<key> (again 2)`. `javap_check.py` checks the reader against `javap -p -s -v -c`
for flags, members, order, `InnerClasses`, `EnclosingMethod`, every bootstrap handle, the constant behind each `ldc`
of a class, a method handle, a method type or a dynamic constant, and each method's `Exception table` in order.
No cell's code loads a handle, a method type or a dynamic constant, so `javap_check.py --planted DIR` also runs it
over the class `class_bytes.py` assembles (one of each, and an exception table with two typed handlers and a
finally) and over each of that class's seven plants.

Rows do not say whether a class is valid, so a build's classes are linked before they are read
(`class_file_rows.read_linked`, for this suite and the lifted members' table alike). One JVM a build loads each class
with `Class.forName(name, false, loader)`, which does not initialise it, and links it with `getDeclaredFields`. Linking
verifies a class of the application class loader. The class path is the build's directory, the cell's class path,
then the library. Where a class of this compiler's does not link, the cell's state is `does not link`. Its
observation holds every such class with the verifier's first line, with no address in it, and no class of it is read:
no class row and no run of the program are compared. A class that needs another class the class path does not give
is named apart as `missing a class`, in the same state. The list holds a program in that state in every form, the
whole form's included. Its line binds that observation beside scalac's digest, so it turns red by its name when a
class more or a class less does not link, when the verifier's reason changes, and when the program links.

In the whole form, a program whose class of scalac's capture does not link counts as `no oracle`. It is pinned by a
line `no oracle: scalac's class does not link`, which binds those classes with the verifier's first line. A pin that
does not hold, a program in that state with no pin, and a pin the run does not observe are each red, for a program
in the capture's population (see "The whole form").

## Cells and states

The cells are:

- the 59 programs that probe the JVM chain's mechanisms, under `programs/` (`programs.tsv` numbers each one's probe);
- the 15 lifted and lazy fixtures of `tests/support/abi`;
- four cells of separate compilation (`population.SEPARATE`, sources under `separate/`): scalac's library with a
  client built here, the reverse, a Java client of a Scala class, and a Scala client of Java definitions.

Each cell is in one of these states:

- `both build`;
- `refused here`;
- `scalac rejects`, which counts how many this compiler builds;
- `neither`, where the errors are compared by `tests/board/dotty.py::comparable`;
- `refused with no record`: this compiler ends with a refusal's status, its diagnostics file written and holding no
  error, and the refusal on stderr alone. The state holds only where all four of these are observed, and the build
  is `abnormal` otherwise:
  1. the status is 1 or 3, the two this compiler documents for a refusal;
  2. the diagnostics file exists, written by this build into a directory the build's own step emptied, and holds no
     error;
  3. stderr's first line is not empty, and it is kept in the row as the refusal's text;
  4. no products manifest is written.

  Against scalac the state is never equal to anything. Between two binaries of this compiler, two such cells are
  equal only when their refusal texts are equal;
- `abnormal`, which is never one of the other states.

A build is judged by its exit status and its located errors together (`sides.verdict`, the one judge the lifted
members' table calls too). A status this compiler does not document is abnormal; 127, a compiler that could not
start, is one. A run's output is a row. Each build writes into its cell's directory, emptied by the build's own step
first. A build that did not run therefore leaves no diagnostics file and no products manifest to be read, and is
abnormal.

Fourteen programs of the whole form are `refused with no record` at master. The refusal is the finding: it has no
diagnostic, so it is neither `refused here` nor `abnormal`. Two producers print it:

- the JVM back end, exit 3 (`src/main.rs` 2791-2797): `class_through_path_inline_parameter`, `inline_outer_private_member`,
  `inline_outer_this_in_local_class`, `inline_outer_through_block_class`, `inline_parameter_path_pattern`,
  `local_trait_default_clause`, `right_assoc_swap_local_receiver_default`, `std_small_members`;
- the TASTy writer, exit 1 (`src/main.rs` 2938-2944; its messages from `src/tasty/write/pickle.rs` 799 and 946):
  `conversion_nested_class_prefix`, `early_param_kind_one_file`, `early_param_kind_own_bound`,
  `import_own_parameter_context_bound`, `param_bound_refinement_member` (scalac rejects it),
  `wildcard_bound_fbound_accepted`.

What each option given to this compiler leaves to be read is checked after its build (`sides.py`): the diagnostics
file, the products manifest and its `target`, the jar cache left unwritten, and a client's classes on the class
path. The self-test drops each option through a wrapper and the build turns red by that effect.

## Mechanisms

`rules.py` holds one rule per kind of difference and per family, each with the dotty lines it rests on. A member's
family comes from what the class file states, or from scalac's pickle of the cell read when the record was made.
The pickle is read by the lifted members' recogniser, `tests/lifted-members/lifted_rows.py` `family`, over this
reader's rows. A family told by a name is marked as such in `rules.py`. A rule wider than its family is refused when
the table is read. The run prints the rows and cells by mechanism, and every `not explained` row.

## The list and the record

`known.tsv` has one line per cell and mechanism. Each line is bound to two digests:

- the digest of scalac's record of the cell;
- the digest of this compiler's whole observation, without the source line a method's code starts at, which
  nothing compares. A diagnostic's line is part of the digest.

A difference with no line fails the run. So does a stale line, or a line whose mechanism the run does not see. A
build of this compiler's that ended abnormally fails the run by name whatever the list holds, for every cell the run
judges: the cells, the whole form's programs over a whole or a partial population, and either binary of the
two-binary mode. And the run's exit is red wherever it counts an abnormal build: a run whose last line counts one
and that holds no red (a path the judge would have missed) is red by a line that names this. An attribute the reader cannot read is a row
(`unread`) even where both sides hold it alike: what is not read is not compared. To
write the list again, run `run.sh --whole --capture DIR --no-self-test --list FILE`: the two cells with a
scalac-built library or client are observed only in the whole form, whose programs are never listed.

`expected.tsv.gz` is scalac's record of the cells. It is made by `run.sh --oracle` and bound to the cells' bytes and
to the oracle by `inputs.tsv` (`tests/support/inputs.py`). The oracle includes the digests of the tools that made
the record from scalac's output: the reader, its parser, `sides.py`, scalac's side and the pickle reader.
`tests/support/record_inputs.py` would bind it besides to every other file its recording reads, found from a
declaration and checked by a witness of the recording, and to the library jar's bytes. The gate's line starts no
scalac. The two cells with a scalac-built library or client run only in the whole form.

Every JVM the suite starts goes through `tests/support/jvm.py` and every process through
`tests/support/program_observation.py`'s launcher; the self-test holds the suite's files to the first.

## The whole form

The whole form is run by hand, not by the gate's line:

```
run.sh --whole --capture DIR --no-self-test --rows FILE --list FILE
```

It compares the one-file programs of `tests/cases`, with scalac's side read from a capture made by
`tests/lifted-members/capture.py DIR` (the same scalac command). These programs are not run. A program of the
capture's population that the capture holds no status of, or whose scalac run ended abnormally, counts as `no
oracle`.

A capture's POPULATION is the programs it was asked to hold: `capture.py` writes the stems it was run over, in order,
and their count to `population.json` in the capture's directory when its run ends (`--cases DIR` captures another
directory's programs, one or a few of them). A pin or a listed line binds when its program is in the population. A
program of `tests/cases`' whole form that the population does not hold is outside it: it is not judged, and the run
counts and says it in one of two words, the last line carrying the same:

```
population: partial, <k> of <n> whole-form programs; outside it and not judged: <p> pins (<programs>), <l> listed lines of <m> programs
population: whole, <n> programs
```

A whole population says the same `outside it` words where a pin or a listed line names a program `tests/cases` does
not hold. Over a partial population the summary is not compared, and the two-binary mode runs and judges the programs
the population holds: a reviewer may run a part's two-binary proof over a capture of one or a few programs, and its
last line says that it is partial. A population that names a program whose directory is absent is red. A capture
made before `population.json` was written names none: it is read as its directories that hold a `status.json`, said
so in one line.

Each program's capture is bound to the digest of its source bytes, scalac's identity (its version and the digest of
each jar it runs from) and its options. `capture.py` keeps a program whose binding holds and captures again, into an
emptied directory, one whose binding does not. A whole run reads no class of a program whose binding does not hold
for the source as it stands. It names the program as a stale capture and is red. `--record` writes nothing then.

The whole form keeps no list. Its summary at master, `whole-summary.tsv`, is kept instead: a line per rule with its
rows and cells, and a line per state with its count. The summary is bound to the population's files, to scalac's
side as the run reads it, and to the digests of the tools that make it. Every whole run compares its summary with
the kept one and is red where a count moved or the binding is stale. Only `--record` writes it again, and not from a
run with a fault or an abnormal build, whose cells it names:

```
run.sh --whole --capture DIR --no-self-test --record
```

`--record` needs the whole population of a capture that names it. Over any other it writes nothing and refuses in one
line, exit 2, which says how to run a partial population (without `--record`):

```
class-oracle: RED --record writes the summary of the whole population, and this capture's is partial: 1 of 2965 whole-form programs (a partial population is judged without --record)
class-oracle: RED --record needs a capture that names its population (population.json, written by tests/lifted-members/capture.py when its run ends): capture again over tests/cases
```

The lifted members' `--oracle --capture` refuses the same captures in one line.

A slice proves itself with two binaries of this compiler, master's and the head's, against the same scalac side:

```
run.sh --whole --capture DIR --no-self-test --master MASTER_BINARY --claims RULE [--claims RULE]...
```

`TEQ` is the head. Every row that moved is printed with its rule. A row against scalac compares a method's references
as multisets, one for each family. So the two-binary record also keeps each binary's ordered references. A method both
binaries hold, in which a reference they share comes in another order, is the row `references in order between the
binaries` (`changed`). It carries the rule of the method's `references: order` row. Two calls swapped beside a boxing
difference that both binaries share are two rows, not one. A row moved when it differs at master and is equal
at the head (`turned`), is equal at master and differs at the head (`broken`), differs at both with another value
or rule (`changed`), or belongs to a cell whose state moved (`state`). With claims, the run is red when a moved row
is of no claimed rule, when a row is broken, when no claimed row turned, or when a claim names a rule that no row
carries. `--claims` is given once per rule because rule names hold commas. Master's summary is compared with the kept
one.

## The lifted members' table

The lifted members' table (`tests/lifted-members`) now reads class files through this reader (`lifted_rows.view`).
It reads this compiler's pickles from a copy that holds the `.tasty` files alone (`observe.tastys_alone`). The reason
is that dotty's TASTy reader puts a pickle's directory on its class path, and the products directory also holds this
compiler's runtime classes under scalac's packages with no pickle beside them, which that reader fails on. A pickle
that cannot be read even alone is listed under the family `pickle read alone: <what is stable of the failure>`, which
is also all the observation holds of it. One rule decides it for every failure (`run.pickle_failure`): the form `the
reading reported errors` where the reading reported errors, else the class of the exception that ended the reading.
The exception's message is not stable. Dotty computes a type error's message only when it is asked for, in the
reader's failing state. Twenty reads of this compiler's pickle of `refinement_match_alias` under Java 24 gave
`RecursionOverflow: TypeError` eighteen times and `RecursionOverflow: Recursion limit exceeded.` twice. The message
is kept for the reader in the list's last column, bound by no digest.

Its builds are judged by `sides.verdict` too, with this compiler's diagnostics file written beside its products. A
build that ended abnormally is red whatever its list holds. Two refusals are equal only when both are refusals by that
judge. Their diagnostics are not compared there. A refusal with no record is a `build` difference, never equal to a
refusal. A listed line binds the observation without the verdict. The verdict is computed from the exit and the
streams the line binds, and from the diagnostics file. A build whose class does not link is the family `does not link`: its one row holds every
such class with the verifier's first line, the line's digest binds them, and no other row of the program is compared.
`--oracle --capture` makes no record of a program whose class of scalac's capture does not link, where this suite's
list pins it so. The pin is written in one place, this suite's `known.tsv`. `sides.read_pins` reads it for both
suites and `sides.pin_faults` judges it for both. A program in that state with no pin, a pin that does not hold and a
pin the capture does not observe each fail the record, for a program of the whole form; a pin of a program
`tests/cases` does not hold is not judged, and said. The record is made only from a capture whose population is the
whole form (above); over another, `--oracle --capture` refuses in one line.

Its record, `expected.tsv`, holds the cells and the whole form's programs of `tests/cases` (from a capture made by
hand), and is bound by `tests/support/inputs.py`, each program's record to that program's own files and to the
oracle's versions and options. `tests/support/record_inputs.py` would bind it besides to the tools that make it
(`scalac_side.py`, `observe.py`, `lifted_rows.py`, `Members.scala`), every other file its recording reads and the
library jar's bytes.

## The rows no rule names

The cells' `not explained` rows were each read against both sides' class files. A row stays `not explained` when the
mechanism was not read at dotty's lines, or when the fact a rule would decide it from is not in what the comparison
holds. Where the difference is this compiler's own form, the line names where `src` decides that form. A dotty line
marked "found, body not read" was located by its name and not read through: it names where to read, not a mechanism.

| Rows | Programs | What differs | Why no rule names it |
|---:|---|---|---|
| 23 | `lazy_local_class_names`, `lifted_class_literal_block`, `lifted_local_class_dead_branch_capture`, `java_enum_static_cases`, `local_class_in_constructor_closure`, `local_trait_capturing_proxy`, `outer_path_through_local_classes`, `private_member_from_local_class` | A local class one side alone has (16), and the references and class literals that name it (7). This compiler names a local class by its name, the file's tag and an offset (`Local$1oeca1o_376`), with no `EnclosingMethod`. Scalac names it `Owner$Local$1`. | This compiler's own form, decided in `src/jvm/mod.rs` 472-485. The classes are left unpaired. Pairing by the pickle's declarations and order of definition needs local classes in what the pickle reader returns: its `walk` (`tests/lifted-members/Members.scala`) prints a class's own definitions and nested classes and does not enter a method's body, where a local class is. Pairing by spelling is not done. `E$A$V` is this compiler's class of an enum case, named at `src/jvm/mod.rs` 470. |
| 5 | `lazy_descriptors`, `lazy_vals` | A captured outer field `$this13m3fou_578$c0` against `$outer`: 2 fields one side alone has, 3 references | This compiler's own form: `src/jvm/classes.rs` 2016 names the field `<name>$c<i>`, and `$outer` only for a given class. |
| 4 | `lazy_descriptors` x2, `lifted_case_apply_block`, `closure_capturing_value_class_of_array` | Calls into this compiler's runtime object `scala/runtime/jvm$package$` (its `equal`) | This compiler's own form: its runtime's members (`src/jvm/runtime.rs` 42). |
| 6 | `closure_capturing_value_class_join` x2, `pure_statement_value_class_effect`, `tailrec_value_class_parameter`, `tailrec_value_class_receiver`, `value_class_union_capture` | `hashCode$extension`: static `Integer.hashCode(I)` and `Long.hashCode(J)` against a virtual `hashCode()` | Neither side's form was read at dotty's lines. |
| 26 | value classes, traits and modules of 19 programs | Method order | Places a member's order may come from: `SyntheticMembers.scala` 732 (`syntheticMembers ::: impl.body`, the one line read), `Mixin.scala` 337-353 (found, body not read), and the back end's static initialiser (`BCodeSkelBuilder.scala` 214-270, the existing rule). An `order` row holds a class's whole order, so it cannot be split a placement each. Splitting it is the representation to build first. |
| 5 | `lifted_dead_branch_return`, `lifted_dead_branch_this_capture` x2, `lifted_dead_branch_var_capture`, `volatile_captured_var` | A closure's or lifted method's descriptor: scalac's `()I` against a receiver or a cell and an `Object` result here; `VolatileIntRef` against `ObjectRef` | CapturedVars' volatile cell (`CapturedVars.scala` 33-40) was read. A descriptor's family names a cell only where both sides hold one, and a receiver only where the static bit flips. |
| 4 | `private_lazy_val_nullable_field`, `private_member_from_local_class`, `value_class_union_capture`, `tailrec_value_class_receiver` | A private accessor public here; scalac's `final` on a value class's tail-recursive method | Not read at dotty's lines. |
| 2 | `lazy_val_byname_field_nulling`, `lazy_descriptors` | Scalac nulls a field that only the lazy initialiser uses (`putfield`) | LazyVals' `nullableFor` and `nullOut` (`LazyVals.scala` 53, 211, 233: found, body not read). |
| 3 | `lazy_vals` | An inner object's constructor takes its outer and checks it for null here | ExplicitOuter's `needsOuterIfReferenced` and `needsOuterAlways` (`ExplicitOuter.scala` 205, 216: found, body not read). |
| 7 | `static_member_of_companion`, `static_method_reading_private` | Scalac calls `C.f` statically; this compiler calls the module and has 3 methods scalac does not | Both programs declare `@annotation.static` members. MoveStatics (`MoveStatics.scala` 25: found, body not read). No family reads the annotation. |
| 3 | `null_typed_field` | Fields of `Null` and `Unit` read and written | Memoize's `isErasableBottomField` (`Memoize.scala` 122-176) names the absent field. The references follow it, but no reference family is decided from it. |
| 3 | `superclass_parameter_alias` | `x$accessor` against the field `p37$B$$x` | ParamForwarding (`ParamForwarding.scala` 32: found, body not read). |
| 9 | `nested_nonlocal_return`, `local_def_in_byname_argument`, `lifted_written_dollar_names`, `lifted_dead_branch_this_capture`, `lifted_dead_branch_return`, `lifted_pure_closure_return`, `closure_capturing_value_class_of_array` | `invokespecial` against `invokestatic` of a lifted local def; NonLocalReturnControl's handler on one side; `$anonfun$adapted` on scalac's side alone | These follow LambdaLift's static flag and NonLocalReturns. A reference's family is decided from the reference alone, so the callee's family is not known to it. |
| 4 | `closure_in_super_constructor_argument`, `constructor_only_parameter`, `trait_wildcard_var_set_by_class`, `wildcard_var_set_by_super_constructor` | A field written here that scalac does not write (a constructor-only parameter, `var x = _`), and `B$superArg$1` against a field write | HoistSuperArgs (`HoistSuperArgs.scala` 31-58: its doc comment read, its code not). The others were not read at dotty's lines. |
| 21 | `lazy_descriptors`, `lazy_vals`, `lifted_case_apply_block`, `applied_closure_in_pattern_guard`, `array_apply_class_tag_once`, `closure_capturing_tuple_bound`, `java_enum_static_cases`, `private_lazy_val_nullable_field`, `pure_statement_value_class_effect`, `value_class_union_capture` | `new Tuple2` against `Tuple2$.apply`; a case class's members reading the field, not the accessor; `MatchError`; `Tuple1$mcI$sp`; an enum's static initialiser; `scala.package$.Ordering`; a module's accessor called against its field read | Each read on both sides, not at dotty's lines. `new Tuple2` is this compiler's own form, but where `src` decides it was not found in this round, so it is not counted as own form. |
| 2 | `inherited_erased_clash_called`, `opaque_array_comparison` | Rejection text: `Name clash between inherited members` (8:7) against `Found: Sub => Boolean` (10:53); `p58.Arr[Int]` against `Arr[Int]` | The first names ElimErasedValueType's clash check (`ElimErasedValueType.scala` 85-132, the existing rule's lines); this compiler reports another error at another place, and why was not read. The second is how the type's prefix is printed, not read at dotty's lines. |
| 5 | `java_client_of_scala_class`, `scala_client_of_java_definitions`, `lazy_val_byname_field_nulling`, `serialized_closure`, `wildcard_var_set_by_super_constructor` | The run's output | The first two differ by the repeated Java annotation `@j.R`, which names `@j.Rs` as its container (`@Repeatable(Rs.class)`). Scalac's class holds `@j.Rs({@j.R(2), @j.R(1)})` (RepeatableAnnotations' `aggregateAnnotations`, `RepeatableAnnotations.scala` 32-45). This compiler's class has no `RuntimeVisibleAnnotations` at all, so `getAnnotationsByType` counts 0. The annotations row itself is held by that rule. The other three runs are in the rows above. |

Three rules were added from this reading. The back end's static module class makes the fields of a static module
class static and moves its body into the static initialiser (`BCodeSkelBuilder.scala` 176, 181-186, 208-212): 2
field flags and 6 references. Memoize's release fence (`Memoize.scala` 88-98, 168-174): 1 reference. The typer's
check that no user template extends `PolyFunction` (`Checking.scala` 994-1000): `user_class_extending_polyfunction`,
which scalac rejects at 2:17 with "`PolyFunction` marker trait is reserved for compiler generated refinements" and
which builds here. 132 rows stay `not explained`. 32 of them are this compiler's own form, from the first three lines
of the table.
