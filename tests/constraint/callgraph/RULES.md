# dotty 3.8.4's constraint handling as a call graph: the rules

Every number in `units.md` is computed by `run.sh` from dotty's sources at the tag `3.8.4` (read with `git show`, never
the checkout's working tree) and the two tables written by reading, `resolve.tsv` and `entries-spec.tsv`. Run it as

    SCALA3=<a scala3 checkout holding the tag 3.8.4> tests/constraint/callgraph/run.sh <out dir>

It writes `nodes.tsv`, `edges.tsv`, `boundaries.tsv`, `ambiguous.tsv`, `closure.tsv`, `sccs.tsv`, `open-ambiguous.tsv`,
`node-units.tsv`, `units.tsv` and `rows-units.tsv`, and fails when an ambiguous reference could change the closure
(`open-ambiguous.tsv` not empty). The scripts are Python 3 with the standard library alone.

## The parse (extract.py)

- Comments and string literals are blanked with the line structure kept; an interpolation's `${...}` is code (its own
  strings blanked in turn). All 488 files of `compiler/src/dotty/tools/dotc` keep their lines and columns.
- A definition (`def`, `class`, `trait`, `object`, `enum`; a class-level `val` inside a named entry range, rule U2) is
  found by its keyword and extends while the lines are indented deeper (a line at its own indentation that continues
  it, `}` `)` `end` `else` `catch` `.` and the like, belongs to it). A `def` nested in a `def` is its own node:
  `TypeComparer.recur.secondTry.compareTypeParamRef@455` is the node of `compareTypeParamRef` at line 455, nested in
  `secondTry`, nested in `recur`, a member of class `TypeComparer` (an object's name ends in `$`).
- A def's parameters and its first value clause's arity come from its header, read whole: its clauses to their
  closing brackets (a parameter's default value is inside them), then its result type to the `=` or `{` that begins
  a body. A header that reaches, at the clauses' depth, a line beginning another definition or the end of the class
  body has no body: the def is abstract (`nodes.tsv`'s `abstract`). Its local vals, lambda parameters and case
  binders shadow a definition of the same name.
- A class's self type (`this: ConstraintHandling =>`, its body's first statement) is read with the class.

## The universe (the nodes)

- U1: every definition of `core/ConstraintHandling`, `OrderingConstraint`, `Constraint`, `TyperState`,
  `GadtConstraint`, `PatternTypeConstrainer`, `TypeComparer`, `typer/Inferencing` and `typer/ProtoTypes`.
- U2: the brief's named ranges elsewhere: Implicits 239-364 (eligibility), 1286-1289 (`wildProto`, a class-level val),
  1429-1432 (the retained candidate states merged); Applications 1697 (`widenEnumCase`).
- T: any other definition whose own lines touch the store (`typerState`, `TyperState`, `gadt`, `gadtState`,
  `.constraint`, an unshadowed `constraint`, `ownedVars`, `setNewTyperState` and the like: touch S) or the handling's
  state (`frozenConstraint`, `caseLambda`, `homogenizeArgs`, `comparedTypeLambdas`, `canWidenAbstract`, `poisoned`,
  `myNecessaryConstraintsOnly`, `addConstraintInvocations`, `myTrustBounds`, `trustBounds`: touch H). A member of a
  store class (Constraint, OrderingConstraint, TyperState, GadtConstraint, GadtState, ProperGadtState) touches S.
- E: any other definition entering the relation by name (`TypeComparer.x`, `comparing(...)`, `typeComparer`).
- P (the cut's one widening): a definition of `core/Types`, `TypeOps` or `TypeApplications` that a node names and whose
  own lines name a U1, U2, T or E node unambiguously stands on a path between two: it joins; repeated until nothing
  joins (four rounds). Anywhere else the cut is the boundary.
- B-cc: capture checking (`cc/`) stays outside whatever it touches: the programme's named boundary (its section 1, last
  row: `makeVarState`, `subCaptures`, the frozen decision selecting a closed state, TC 2926 onward).

## The edges (one per reference that names a node)

Each edge is `caller callee caller_file caller_line kind how`. A reference resolves, in this order:

1. R (by reading): `resolve.tsv`, keyed by file, line and name, each row with its reason. A `-` callee means the
   reference calls no definition (a field, an `Int` or flag operation, a library call, a string's text).
2. An assignment `x = e` calls the setter `x_=` where one is defined (dotty's `constraint = c`), and nothing otherwise
   (a named argument, a variable). A SELECTED assignment `r.x = e` calls the setter `x_=` resolved as a selection on
   the same receiver, with the selection's receiver rules (TyperState 186, `targetState.constraint = constraint`, is
   `constraint_=`, 65-70); a var with no setter's definition is a field write and calls nothing.
3. Lexical: the enclosing defs' nested definitions, then the enclosing classes' members and their parents' (the parsed
   class headers with the hand-read parents of `extract.py`'s `PARENTS` merged: one hierarchy) together with the
   members of the class's self type and its parents (dotty's `this.type & SelfType`: GadtState's body names
   ConstraintHandling's members, GadtConstraint 169, 226, 265), then the members of an object the file imports with
   `.*` or `.{...}`. The self type is no parent: a class's definitions override nothing of it, and dispatch never reads
   it. `this.` selects through the self type the same way.
4. Selection `r.f` and infix `a f b`, in order: `this.` (the class's lineage); a receiver read by its form (`ctx.` and
   `xCtx.` a Context, `typerState.` a TyperState, `constraint.` a Constraint, `gadt.` a GadtConstraint, `gadtState.`
   a GadtState, `comparing(_.` and `explained(_.` a TypeComparer, `TypeComparer.` its object, and the rest of
   `RECEIVERS`); a capitalised receiver is that object; `super.` the parents' definition; a simple receiver's written
   type at its binding (a `case r: T`, a parameter, a typed val) reaches the definition `T` inherits (kind `-typed`,
   static) and the overrides in `T`'s subclasses (dispatch); a library name (`LIBRARY`: `apply`, `map`, `add`,
   `contains`, ...) whose receiver was read as none of the universe's classes is a library call.
5. D (a selection whose receiver's type is not read): for the type-layer names of `TYPE_FAMILY` (`&`, `|`, `<:<`,
   `underlying`, `stripTypeVar`, `isRef`, `bounds`, `subst`, ...) the receiver is taken as a `Type`: Type's definition
   is reached, and every override in a subclass by dispatch. Every `&` and `|` site was read; the exceptions (an
   `Int` operation, `Period.&`, `FlagSet.|`, `Atoms.&`, and the `TypeBounds` overloads) are rows of `resolve.tsv`.
6. A name one class of the compiler defines resolves there; a name only outside the universe is a boundary; any other
   reference is AMBIGUOUS (`ambiguous.tsv`) and makes no edge.

Overloads are told apart by the call's argument count where it fits on the line (`-overload`, "overload by arity").
Dispatch: a definition reached reaches each override of it in a universe subclass (kind `dispatch-override`, or
`dispatch-abstract` for an abstract member's implementations): an `override`, or any definition of an abstract
member, with the same count of parameters (a default an override drops does not change it: OrderingConstraint 669
overrides Constraint 109) and the same parameter type; an overload of another parameter type is no override
(`TypeBounds.&(TypeBounds)` is reached only from the three sites where both operands are bounds). The relation of
every abstract declaration of the universe to its implementations is written whole, whether or not a call reaches it
(`implementations.tsv`, `-` where none is found: an anonymous class's member, `new C { def m = ... }`, is not read as
an implementation; such a declaration is counted in forms.tsv and placed unresolved).

- N (nested): a definition nested in a node that no reference names (a method of a local or anonymous class the node
  makes, `new TypeMap { def apply ... }`) is reached from its encloser.
- N2 (instance): `new C` or `C(` of a class of a whole file reaches C's overriding members (a `TypeMap`'s `apply`, an
  accumulator's `foldOver`, a traverser's `traverse`), which run on the instance. NOT IN A PATTERN (rule P1).
- P1 (pattern): `C(...)` in a pattern (a case clause's pattern up to its guard's `if` or its `=>`, a `val`/`var`
  pattern definition's left side, a generator's pattern before `<-`; `case class` and `case object` are definitions) is
  an extractor pattern, not a construction: an edge to the companion's explicit `unapply`/`unapplySeq` where the source
  defines one (ProtoTypes 821, `PreciseConstrained(...)`), and none for a case class, whose synthetic unapply reads the
  fields (ProtoTypes 779, `case FunProto(...)`, counted in forms.tsv).

## The closure, the components, the units (closure.py, units.py)

- The closure: the nodes touching S or H, the entries (`entries-spec.tsv`: every function of ConstraintHandling,
  OrderingConstraint, Constraint, TyperState and GadtConstraint; the comparer's constraint paths; the consumers of
  the programme's section 4), and every node on a call path between two touching nodes (reached from one, reaching
  another). An ambiguous reference makes no edge, and the run fails if one of its candidates reaches a touching node.
- The strongly connected components: Tarjan's, over the closure's edges.
- The landing units: M0, a component is never split; M1, components naming one variable of the handling's or the
  comparer's state (`state_vars` in nodes.tsv: the handling's CH 38-128, the comparer's TC 43-191) land together, a
  flag with the writers it governs; M2, components holding members of one store class land together (Constraint with
  OrderingConstraint; TyperState; GadtConstraint with GadtState and ProperGadtState), one representation; M3, units
  that call each other after M1 and M2 land together, until the graph of units is acyclic.

## U1's landing and the map's check (landing.py, check.py)

- landing.py places each of U1's definitions by its position against the core cycle (U1's largest component):
  `cycle`, `reaches` it, `below` it, or `unresolved` (an abstract declaration with no implementation in
  implementations.tsv, placed at the switch, never ahead). Its docstring states the landing classes. A member of the
  core component placed anywhere but `cycle` fails the run.
- check.py ends run.sh: a core member not `cycle`; an abstract declaration without an implementation placed ahead; a
  call of an abstract declaration whose site does not reach each of its implementations; the calls through
  GadtState's self type missing or their callers placed below the core. Its self-test, run first, plants one fault of
  each class (Constraint.replace's dispatch edges deleted among them) on a copy and requires each red and the copy
  unplanted green.

## The owners of the rest (units.py, rule O; owned-outside.tsv)

A definition of the universe outside the closure (it touches neither the store nor the handling's state and stands on
no path between two that do) is owned by its nearest enclosing definition's unit where that one is owned, else by its
callers' unit where its owned callers lie in one unit (in several: the first, listed); repeated until nothing changes.
`owned-outside.tsv` lists each with its owner and why; `rows-units.tsv` marks a row's definition owned so `(rule O)`. A
definition no owned one encloses or calls takes no part in the constraint handling and has no owner (the two tracing
helpers of the capture-checking rows, `logUndoAction` and `traceIndented`, are the capture-checking boundary's).

## The boundaries (boundaries.tsv)

A name a node references that resolves only outside the universe is a boundary: the function the graph stops at. Its
contract classes are in `units.md`; each boundary definition is classed by its file, and as re-entering where its
own lines name a node (one level, computed).

## What the parse cannot see (the method's limits, named)

`forms.tsv` is the extractor's own summary of the source's forms that reach a definition: each form with its count over
the universe, its first place at the tag with that line, and what was recorded (the edge, or none, counted). An edge the
source does not show is worse than a missing one that is counted: a form the parse cannot resolve is counted there and
named, never guessed. Besides the counted forms, two are invisible to a reading of the text and are named here:
- A one-line string's text is read as no token: its non-space characters become a placeholder that is no space,
  no identifier and no operator character, so that `em"... ${param} ..."` cannot read as `em param`, an infix
  call; an interpolation's `${...}` is code. A triple-quoted string's lines stay blank (the parse reads a line's
  indentation from its text).
- a by-name argument's calls are recorded as the caller's, where dotty runs them in the thunk the caller passes (the same
  edges, another frame);
- a given or an implicit conversion the search finds is not in the text: forms.tsv counts the calls of defs with a
  using/implicit clause as the upper bound of the edges this hides.

- A call through a function value (a lambda passed and applied elsewhere) is an edge from the definition that names
  the function where it is named, not where it is applied.
- An implicit conversion or an extension method applied without its name written is no edge.
- A reference on a line that continues an expression from the line above reads its receiver from that line's end.
- A class-level `val`'s initialiser is a node only inside a named entry range (U2).
- A def whose body begins on the next line at the def's own indentation keeps that line as its body (dotty's
  `def f(...) =` over `trace(...):`, Inferencing 713-714 and ProtoTypes 86-87, the two places in the universe's files).
- A KNOWN LIMIT, COUNTED: a member of an anonymous class instance (`new C { def m = ... }`) is not read as an
  implementation of C's abstract member. Three declarations have no other implementation and are written
  `unresolved` (implementations.tsv `-`), placed at the switch, never ahead: OrderingConstraint's `ConstraintLens`
  `entries`, `updateEntries` and `initial` (49-51), implemented by the instances `boundsLens`, `lowerLens` and
  `upperLens` (101-122). forms.tsv counts them; check.py fails when any other declaration is unresolved.
