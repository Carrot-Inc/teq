# The match reducer's ledger: dotty's reduction, function by function

What the port of dotty 3.8.4's match type reduction holds, row by row, before any code: for each row, dotty's
functions (file and lines at the tag, `git show 3.8.4:compiler/src/dotty/tools/dotc/<file>`), their nodes in the
constraint programme's map (`tests/constraint/callgraph/`), teq's functions today (master db20974a83), the
disposition, and the cases of this suite that pin it. The data is `ledger/`:

- `ledger/ledger.tsv`: the 24 rows.
- `ledger/callers.tsv`: every caller of teq's `normalize` and `reduce_head` outside the reducer, with its dotty
  counterpart site read at the tag and the operation dotty uses there (section 7b of the design).
- `ledger/concrete.tsv`: row 9's audit of `is_concrete` against `MatchTypes.isConcrete`, case by case.
- `ledger/owners.tsv`: computed. Every node of the rows against the map: its unit, the unit's owner, the (P) row of
  `units.md` that names it, and whether this ledger and the map both claim it.

`SCALA3=<a scala3 checkout> python3 tests/match-reducer/ledger/ledger.py --check` holds each reference to its source:
each teq `file:line name` names a `name` its file defines, callers.tsv is every call of the reducer's functions
outside it and each row such a call (found by its file, its function, the call's name and its ordinal among that
function's calls of it), each dotty range at the tag defines the names cited, each node is in the map, each cell is a
case of `cases.tsv`; and `owners.tsv` is what it computes (without `--check` it writes it). A teq line number is a
reader's and is never compared: a landing that moves lines leaves the check green, a call moved into another function
or a new call turns it red (`--self-test` plants both).

## The dispositions

- PORTED HERE: the reducer's port lands it (the design's step 4 unless said), the old implementation deleted in the
  same commit.
- SHARED: one copy, named, which the reducer calls and another caller keeps calling.
- STEP 3: a shared contract over teq's infrastructure the reducer stands on (the deep simplification, the interval
  map, the member and product selector, GADT use), landed before the reducer.
- ANOTHER PART: a part of its own, named.
- (P): the constraint programme's. Its map (`tests/constraint/callgraph/units.md`, "The match reducer's (P) rows,
  owned here by definition") owns the rows mr13, mr14 and mr22 by node id; this ledger names them by those ids
  (rows 13, 14 and 22) and owns none of them.

## Where this ledger and the map both claim a function

`owners.tsv`'s `both claim` rows: nodes this ledger marks PORTED HERE or STEP 3 that the map places in one of the
programme's units. Two kinds, by what the map says:

- Named by `units.md`'s mr13 (the programme's by definition): `MatchReducer.matchCases@3634`,
  `MatchReducer.matchCases.matchLegacyPatMat@3905`, `...matchLegacyPatMat.matches@3911`, `...matchLegacyPatMat.redux@3924`.
  The design's row 8 ports `matchLegacyPatMat` here and its row 13 gives the programme "the poisoned and widening paths
  (TC 3905-3945, 3997)": the map reads the cited lines as the whole legacy matcher and `matchCases` itself.
- Placed by the map's closure in a programme unit (its strongly connected core, U1, and the units below and above it:
  U8, U37, U38, U39, U144, U145) without a (P) row: `MatchType.reduced` and its context functions, `tryNormalize`,
  `analyze`, `tryConvertToSpecPattern` and its `rec`s, `matchCase`, `matchSubTypeTest`, `matchSpeccedPatMat`, its `rec`
  and `matchArgs`, `recur`, `paramInstances`, `instantiateParams`, `instantiateParamsSpec`, `provablyDisjoint` with its
  boundary, base and argument functions, `provablyDisjointTypeArgs` and its parts, `Type.simplified` and
  `TypeOps.simplify`. The map's `units.md` says its cut of match type reduction is data for a question, "no split
  made here".

Which owner each of these has is not decided here (the questions of the part's first commit).

## Row 9: `is_concrete` against `MatchTypes.isConcrete`

teq's `is_concrete` (src/typer/import_check.rs 642) is the port of `MatchTypes.isConcrete` already: at the tag
`CheckRealizable.scala` 117 calls `MatchTypes.isConcrete`, and teq's realizability check (import_check.rs 592) calls
`is_concrete`. `concrete.tsv` holds the audit, case by case. The differences, none changed here:

1. teq normalizes deep (every match type in the type) where dotty takes the outer reduction (`tp.normalized`,
   MatchTypes 22).
2. An opaque type seen from outside its scope: dotty false (its info is bounds), teq true (a class of kind Opaque).
3. A wildcard argument (dotty's TypeBounds, a proxy of its upper bound): teq false by its last arm.
4. `RecThis`: teq true, dotty its binder's parent's answer.
5. A class selected through a path (teq's `Nested`, dotty's TypeRef to a class): teq false, dotty true.
6. A polymorphic function type (teq's `Poly`): teq true, dotty false (no HKTypeLambda); not a scrutinee's part.

## Row 19: `productSelectorTypes`' counterpart

Master db20974a83 has none. teq's pattern typer takes a product extractor's result apart by
`product_result` (src/typer/exceptions.rs 871: a tuple class, or a class flagged `case`) and `class_field_types` (the
constructor's fields): a class's flag and its constructor, not dotty's fact (`Applications.productSelectorTypes`
145-150: the type's contiguous parameterless members `_1`, `_2`, ..., through `extractorMember` 57-58). The
disjointness side reads constructor fields too (`param_is_field`, src/typer/matchtypes.rs 757), which the read's
`ctor_field` and `product_selector` cases tell apart from dotty's `typeparamCorrespondsToField` (TypeComparer
3011-3017). An unlanded branch, `feat/extractor-result` (ef1d46a4d3), holds a `product_selector_types`
(src/typer/unapply.rs 83 there); it is not on master.

## Section 7b: the callers, outer reduction against deep simplification

`callers.tsv` decides each caller by its dotty counterpart's operation, read at the counterpart site. In sum:

- OUTER (`tryNormalize`, the NoType boundary kept): every `reduce_head` call (twelve: `is_sub_reducible` makes two, on one line), and `convert_constant`
  (Typer 4953), `type_size` (TypeSizeAccumulator, Types 7115-7117), `is_concrete` (MatchTypes 22),
  `constant_of_type` (Annotations 48, Checking 1556), `scala_mirror_given` (Synthesizer 425-427).
- DEEP (`Type.simplified`, TypeOps.simplify): `simplified` (subtype.rs) and `TypeRepr.simplified` (interp/quoted.rs),
  and every site that gives a typed tree its type, whose counterpart is `Typer.simplify` (Typer 3931-3933, 3943-3951):
  `resolved` and `resolved_type_arg` (substitution.rs), `bind_inline_call` (the argument's type as typed; Inliner
  276-281 applies no operation), `inferred_at_call`, `resolved_type_at`, `resolve_type_ctor`, `apply_method_in_now`
  (three sites), `expand_deferred_inlines`.
- FOLD (compiletime folding): `fold_type` (TypeEval 19-20, TypeComparer.constValue 1737-1744) and `type_level_op`
  (TypeOps 147-152's `tryNormalize` of an applied compiletime operation).
- Both: `constant_of_simplified` (ConstFold 71: `normalized.simplified`); `simplify_constant` is TypeOps.simplify's own
  `tryNormalize` arms (147-152, 181-183), outer reductions inside the deep walk.
- The diagnostic: `adapt_typed`'s `match_type_note` (expr.rs 1342) reads the whole ordered record
  (`matchReductionAddendum`, ErrorReporting 65-73).

## The approximations met, for the burn-down list (left untouched here)

- `pattern_matches` (src/typer/matchtypes.rs 549-563) recognises `S[n]` by the class's name `"S"` among the
  compiletime operations (551), where dotty keys `MatchTypeCasePattern.CompileTimeS` on the symbol
  (`defn.isCompiletime_S(tyconSym)`, Types 5486-5493 at the tag).
- `binder_instance` (575) and `is_abstract_scrutinee` (568): a raw join and meet of a variable's bounds and a shape
  test for "abstract", where dotty reads full bounds and `scrutIsWidenedAbstract` (rows 9, 11, 14).
- `param_is_field` (757): constructor fields for `typeparamCorrespondsToField` (row 19).
- `disjointness_boundary`'s 16 steps (827) and `MAX_DISJOINT_DEPTH` 24 (18, 625); `MAX_DEPTH` 512 (17);
  `same_match`'s depth 8 (1066) (rows 16, 22, 23).
- `record_failure` (432) keeps the first failure only, as text (row 21).
- `product_result` (src/typer/exceptions.rs 871): a product by the `case` flag and the constructor (row 19).
