# Landing units of dotty 3.8.4's constraint handling (computed)

`run.sh` computes everything below from dotty's sources at the tag 3.8.4 (RULES.md states each rule). The universe: 1046 definitions; 4144 edges (`edges.tsv`: caller, callee, the caller's file and line, the kind, how it was resolved); the closure: 796 definitions; 506 strongly connected components (largest [269, 7, 4, 4]); 221 landing units. Edge kinds: lexical 1622, selection 1104, dispatch-abstract 468, dispatch-override 208, selection-typed 196, instance 180, lexical-overload 141, infix-typed 59, infix 59, selection-overload 45, read 38, nested 21, selection-typed-overload 2, pattern 1. The by-reading resolutions are the `read` edges (38, `resolve.tsv` with each reason); dispatch is marked (`dispatch-override` 208, `dispatch-abstract` 468), and so are overloads told apart by arity (`-overload`) and receivers typed at their binding (`-typed`). 15 references stay ambiguous (`ambiguous.tsv`); none has a candidate reaching a touching definition, so none can change the closure (run.sh fails otherwise).

## The finding: one unit holds the core

U1 holds 558 of the closure's definitions: core/TypeComparer.scala 189; core/OrderingConstraint.scala 105; core/GadtConstraint.scala 49; core/ConstraintHandling.scala 47; core/Types.scala 44; core/Constraint.scala 40; typer/ProtoTypes.scala 37; core/TyperState.scala 28; typer/Inferencing.scala 8; core/Contexts.scala 5; core/TypeOps.scala 2; core/Definitions.scala 1; core/Denotations.scala 1; core/TypeApplications.scala 1; typer/Typer.scala 1. Its strongly connected core is 269 definitions (the comparer, ConstraintHandling's insertion and ordering, OrderingConstraint's `validBoundFor`/`replace`, TyperState's commit and merge, the GADT state's bounds, TypeVar's instantiation, isFullyDefined and instDecision, the prototypes' `constrained`, `normalize` and `isMatchedBy`, match type reduction); M1 (the handling's and the comparer's state), M2 (the store classes) and M3 (cycles of units) bring the rest. The cycles are dotty's own, each a path of edges with its lines (`explain.py <dir> <node>` prints the shortest one each way; each step below is written with the line of its call), for instance:

- `OrderingConstraint.replace` (OC 678) -> `replaceParamIn` 743 -> `validBoundsFor` 711 -> `validBoundFor` 582 -> `lub` (OC 551) -> TC `lub` 3501 -> `mergedLub` 2614 -> `isSubType` 2581 -> `recur` 226; and back: `recur` -> `firstTry` 1632 -> `secondTry` 359 -> `compareTypeParamRef` 466 -> `addConstraint` (TC 463) -> `addParamBound` (CH 888) -> `addLess` 866 -> `unify` 408 -> `replace` (CH 467).
- `TyperState.commit` (TS 163) -> `mergeConstraintWith` 189 -> `addToConstraint` (TS 238) -> CH `addOneBound` 800 -> `isSub` (CH 350) -> `isSubType` -> `recur`; and back: `recur` -> `firstTry` -> `isMatchedByProto` 356 -> `SelectionProto.isMatchedBy` (TC 2352) -> `qualifies` 270 -> `normalizedCompatible` 267 -> `commit` (PT 74).

THE CUT ANALYSIS (data for a question, no split made here): the core's largest component left once a named group of definitions is taken out, from `units.py`'s output:

- cut the type layer's forwarders and operations (rule P nodes and core/Types.scala, TypeOps, TypeApplications): 47 taken out, largest component left [191, 6, 2, 2, 2]
- cut the prototypes' matching and argument typing (ProtoTypes' isMatchedBy, typedArgs, isCompatible): 8 taken out, largest component left [235, 5, 4, 4, 3]
- cut match type reduction (MatchType.reduced, MatchReducer): 16 taken out, largest component left [239, 6, 2, 2, 2]
- cut the typer state's commit and merge (TyperState.commit, mergeConstraintWith, Contexts.withFreshTyperState): 3 taken out, largest component left [266, 2, 2, 2, 2]
- all four cuts together: 70 taken out, largest component left [146, 6, 5, 5, 4]

So no group of the four separates the comparer from the insertion: ConstraintHandling's insertion asks the relation (`isSub` for satisfiability, CH 350; `legalBound`'s polarity, CH 277-295; the joins and meets of `addOneBound`, CH 322-333) and the relation inserts (`addConstraint` from the parameter arms, TC 463, 645).

## U1's landing: what is prepared ahead and what is the switch (landing.tsv)

U1 lands whole: what can be prepared lands ahead as parts that change no behaviour, each proved by equality with master, and the switch of the core cycle is one landing with the suite's cells. `landing.py` places each of U1's definitions by the map's facts alone (its docstring gives the rules): its position against the core cycle (`cycle`, `reaches` it from outside, `below` it), the store class it belongs to, and the programme rows its lines fall in with teq's implementation of each (rust-map.tsv). An abstract declaration takes its implementations' position. A position is no claim of equality: a definition lands ahead only with its equality proof, and `ahead by position` lands ahead only where teq has a counterpart for it to replace; where teq has none it lands with its first caller. The status of each definition's counterpart (the same fact; another form, named; absent) is owed per definition, in the same form as the boundary rows'.

- U1: 558 definitions; the core cycle K264 holds 269
- by position: below 273, cycle 272, reaches 10, unresolved 3
- by landing: ahead by position 273, switch 259, interface ahead 26
- ahead by position: core/OrderingConstraint.scala 97; core/Constraint.scala 37; core/TypeComparer.scala 35; core/GadtConstraint.scala 34; core/TyperState.scala 26; core/ConstraintHandling.scala 17; core/Types.scala 14; typer/ProtoTypes.scala 5; core/Contexts.scala 4; core/Definitions.scala 1; core/TypeApplications.scala 1; core/TypeOps.scala 1; typer/Typer.scala 1
- interface ahead: core/GadtConstraint.scala 15; core/OrderingConstraint.scala 5; core/Constraint.scala 3; core/TyperState.scala 2; core/Contexts.scala 1
- switch: core/TypeComparer.scala 154; typer/ProtoTypes.scala 32; core/ConstraintHandling.scala 30; core/Types.scala 30; typer/Inferencing.scala 8; core/OrderingConstraint.scala 3; core/Denotations.scala 1; core/TypeOps.scala 1
- with a programme row: 146; without: 412

The controls the programme names: `TyperState.commit` and `TyperState.mergeConstraintWith` are in the cycle and land `interface ahead` (the typer state's commit and merge as an interface, their merge's semantics at the switch), as does `Contexts.withFreshTyperState`; the constraint's representation (`Constraint`, `OrderingConstraint`, `GadtConstraint`) is `ahead by position` except where its definitions reach the cycle (`OrderingConstraint.replace` through `validBoundsFor`'s `lub`, among others), which land `interface ahead`.

## The read's stage table against the graph

Each forward dependency the read's finding 1 names is an edge here (rows-units.tsv and edges.tsv hold the lines):

| read's stage dependency | the edges at the tag | where the graph differs |
|---|---|---|
| C1 -> C4: `legalBound`'s polarity in necessary mode, CH 277-295 | `legalBound` -> `necessaryConstraintsOnly` (CH 282, 292) | the same; both in U1 |
| C1 -> C4: `addOneBound`'s joins and meets, CH 322-333 | `addOneBound` -> `Type.&`, `Type.|` (CH 329, 330) -> `glb`/`lub` | the same; both in U1 |
| C1 -> C4: OC `validBoundFor` calls `lub`, 543-558 | `validBoundFor.recur` -> `lub` (OC 551) | the same; the store's `replace` reaches it too (above) |
| C1 -> C3: satisfiability, CH 350-353 | `addOneBound` -> `isSub` (CH 350) | the same |
| C1 -> C5: compared lambdas, CH 843-860 | `avoidLambdaParams` reads `comparedTypeLambdas` (CH 844-858) | a shared variable, not a call: M1 lands it with `comparingTypeLambdas` (TC 212) |
| C1 -> C2: frozen containment in `TypeBounds.&`, Types 5750-5769 | `TypeBounds.&` -> `frozen_<:<` (Types 5760-5768) | the same |
| C2: a flag cannot govern C3's writers | `inFrozenConstraint` writes `frozenConstraint`, `caseLambda`; `canConstrain` reads them (CH 482-495, 811-819) | M1 lands them together in U1 |
| C2 -> C6: equality's rollback restores GADT, TC 2188-2193 | `rollbackConstraintsUnless` -> `rollbackGadtUnless` (TC 2191) | the same |
| C3 -> C6: applied GADT bounds, TC 1351-1365, 1515-1520 | `byGadtBounds`, `byGadtOrdering` -> `gadt.contains`, `isLess` (TC 1358-1360, 1517-1519) | the same |
| C4 -> C6: `necessaryEither` restores both, TC 2115-2147 | `necessaryEither` -> `gadtState.restore` (TC 2127-2144) | the same |
| C5: lands separately once its contracts exist | `isSubArgs` (TC 1807) in the core component | differs: the arguments' recursion is in the core cycle |
| C6: no later stage needed | the GADT state's members (M2) and its bounds in the core | differs: GadtConstraint's `fullBounds`, `addBound`, `isSub` are in the core cycle |
| (not in the table) | `TyperState.commit` -> `mergeConstraintWith`; `isMatchedBy` -> `normalizedCompatible`; `MatchType.reduced` -> `matchCases`; `TypeOps.simplify` -> `isFullyDefined` | the graph adds these cycles through the typer state, the prototypes and match reduction |

`constrainResult` (ProtoTypes 86-111) is above U1, not inside it: it calls the core and the core does not call it, so it can land after U1 (the programme's section 4 puts it in the alternatives' unit). `necessaryGadtConstraint` (TC 2175) is above U1 likewise.

## The programme's rows and their units

Each row's cited lines, the definitions overlapping them and their units (`rows-units.tsv`); teq's implementations today; the deleting commit. The cells are `tests/constraint/` cases carrying the row (`cases.tsv`'s `rows` column).

| row | units of its definitions | teq today (1338326ca) | deleting commit |
|---|---|---|---|
| 1 the store | U1 x26, (no definition: fields or the class body) x1 | src/typer/subtype.rs 43-171 (TrailMark, the trail, fresh_var 59, snapshot 79, rollback 93, replay 123, permanent_instance 153, instantiate 163); src/typer/mod.rs 558 (TVars), 1022 (Undo) | the commit landing U1 |
| 2 levels and insertion | U1 x7, U14 x1 | src/typer/subtype.rs 5197 (fix_levels), 890 (bound_recorded); src/typer/mod.rs 2177 (lambda_levels: a per-lambda record, not the per-variable level); src/typer/subtype.rs 4631 (settle_param_vars: settles dependent paths in scope for want of the level) | the commit landing U1 |
| 3 ordering | U1 x3, U21 x1, U76 x1 | src/typer/subtype.rs 1067 (unifiable), 1075 (unify_vars), 1115 (upper_bounds_through_vars), 1123 (bounds_through_vars), 180-265 (the dependency records) | the commit landing U1 |
| 4 a variable against its origin | U1 x5, U29 x1, U40 x1 | src/typer/subtype.rs 272 (deref: one Var), 283 (deref_canonical), 153 (permanent_instance) | the commit landing U1 |
| 5 the frozen scope | U1 x3 | src/typer/subtype.rs 6773 (frozen_sub: the trail's length) | the commit landing U1 |
| 6 the case exception | U1 x5 | none (the match reducer's binders in the shared constraint: src/typer/matchtypes.rs) | the commit landing U1 |
| 7 eligibility | U1 x1, U94 x1 | src/typer/implicits.rs 4103 (fits_target: the candidate through ordinary comparison), 3524 (fits_target_in_pass) | the commit landing U1 |
| 8 equality | U1 x2 | src/typer/subtype.rs 764 (is_same: leaves state, 36 call lines); src/typer/expr.rs 7428 (is_same_type: restores, five call lines) | the commit landing U1 |
| 9 the constrained parameter | U1 x2 | src/typer/subtype.rs 1322-1336 (the Var arms of is_sub 1183), 905 (add_upper), 1085 (add_lower) | the commit landing U1 |
| 10 applied parameters | U1 x6, U1 (rule O) x2 | src/typer/subtype.rs 5684 (app_var_instance), 2503 (app_param_upper), 2517 (app_param_lower), the AppVar arms of is_sub | the commit landing U1 |
| 11 approximation and root | U1 x4, U1 (rule O) x3 | src/typer/subtype.rs 2651 (dependent_underlying), 2678 (capture_wildcards), the path arms of is_sub | the commit landing U1 |
| 12 alternatives | U1 x5 | src/typer/subtype.rs 2205 (is_sub_union_member: first-success selection), 2937 (is_sub_inter_necessary), 1385 (necessary_either's test); src/typer/mod.rs 1747 (necessary_either); src/typer/apply.rs 7172-7195 (sets necessary_either) | the commit landing U1 |
| 13 unions | U1 x5 | src/typer/subtype.rs 2951 (lub), 3224 (soft_lub), 3206 (union_join), 3012 (join), 4248 (glb), 4201 (merged_lub), 4228 (drop_if_sub) | the commit landing U1 |
| 14 arguments | U1 x6, U1 (rule O) x2 | src/typer/subtype.rs 1570-1630 (the argument loop of is_sub), 2678 (capture_wildcards), 2436 (contained_args), 2449 (same_args) | the commit landing U1 |
| 15 GADT | U1 x28 | src/typer/subtype.rs 835 (gadt_known), 2223 (is_sub_by_gadt), 2229 (is_sub_by_gadt_bound), 2231 (the in-use mark) | the commit landing U1 |
| cc capture checking (a named boundary) | U1 x3, outside the closure, no owner x2 | the match reducer names its own (its step0 section 7) | none: a named boundary |
| guard the comparer's recursion guard | U1 x4, (no definition: fields or the class body) x1 | src/typer/matchtypes.rs 17 (MAX_DEPTH 512), the 16-step and 24-level caps (the match reducer's row 22 names them) | the commit landing U1 |
| c-dropTransparentTraits consumer: dropTransparentTraits | U1 x3, U71 x1 | none at src/typer/subtype.rs 3532 (widen_inferred keeps every component); 3105 (is_transparent_trait_type) and 2998 (transparent_join) are another context (the join's transparent bases) | the commit landing U1 |
| c-interpolateTypeVars consumer: interpolateTypeVars | U129 x1, U128 x1, U121 x1, U128 (rule O) x1, U127 x1, U126 x1, U124 x1, U125 x1, U123 x1, U122 x1 | src/typer/subtype.rs 4529 (interp_variances), 4590 (interpolate_open), 3781 (instantiate_vars), 3923 (leave_vars_open) | the commit landing its unit |
| c-isFullyDefined consumer: isFullyDefined and instDecision | U1 x7, U1 (rule O) x4 | src/typer/subtype.rs 4337 (fully_defined), 4350 (inst_direction), 4374 (define_vars_in), 4405 (can_define_further), 4445 (fully_define) | the commit landing U1 |
| c-instantiateSelected consumer: instantiateSelected | U1 x2, U1 (rule O) x1, U188 x1 | src/typer/subtype.rs 5394 (solve_selected_in), 5340 (solve_maximized_in) | the commit landing U1 |
| c-constrainResult consumer: constrainResult | U43 x1 | src/typer/apply.rs 7172-7195 (the expected result with necessary_either), 7043 (solve_application_vars); src/typer/subtype.rs 4598-4606 (interpolate_open compares ordinarily) | the commit landing its unit |
| c-wildApprox consumer: wildApprox and resultTypeApprox | U2 x3, U1 x2, U100 x1 | src/typer/implicits.rs 5056 (wild_approx), 5143 (wild_approx_form); src/typer/conversions.rs 2230 (wild_approx_vars); burn-down line 11 (path_approx) | the commit landing U1 |
| c-widenInferred consumer: widenInferred with hardness, instanceType | U1 x13, U31 x1, U30 x1 | src/typer/subtype.rs 3532 (widen_inferred), 3611 (widen_union), 3574 (widen_or), 3324 (solve_var), 3358 (solve_var_inner) | the commit landing U1 |
| c-necessaryGadtConstraint consumer: necessaryGadtConstraint | U170 x1 | none | the commit landing its unit |
| mr13 match reducer row 13: constrained, inFrozenConstraint, canConstrain, assumedTrue, necessarySubType | U1 x17, U152 x1 | the match reducer names its own (its step0 section 7) | the commit landing U1 |
| mr14 match reducer row 14: the full bounds and approximation | U1 x4 | the match reducer names its own (its step0 section 7) | the commit landing U1 |
| mr22 match reducer row 22: the comparer's recursion guard | U1 x4, (no definition: fields or the class body) x1 | the match reducer names its own (its step0 section 7) | the commit landing U1 |

A row's definition outside the closure is owned by rule O (RULES.md; 135 definitions in `owned-outside.tsv`: by its encloser's unit, else its callers'), marked `(rule O)` above; one neither enclosed nor called by the closure has no unit (`outside the closure, no owner`): the capture-checking row's tracing helpers.

## The match reducer's (P) rows, owned here by definition

- mr13: `ProtoTypes$.constrained@804` (U1), `ProtoTypes$.constrained.preciseConstrainedRefs@817` (U1), `ProtoTypes$.constrained.newTypeVars@830` (U1), `ProtoTypes$.constrained@846` (U152), `ConstraintHandling.inFrozenConstraint@482` (U1), `ConstraintHandling.canConstrain@811` (U1), `ConstraintHandling.assumedTrue@818` (U1), `TypeComparer.necessarySubType@152` (U1), `TypeComparer.recur.widenAbstractOKFor@930` (U1), `TypeComparer.recur.widenAbstractOKFor.apply@932` (U1), `TypeComparer.recur.tryBaseType@944` (U1), `TypeComparer.recur.tryBaseType.checkBase@958` (U1), `TypeComparer.recur.fourthTry@975` (U1), `TypeComparer.recur.fourthTry.compareGADT@979` (U1), `MatchReducer.matchCases.matchLegacyPatMat@3905` (U1), `MatchReducer.matchCases.matchLegacyPatMat.matches@3911` (U1), `MatchReducer.matchCases.matchLegacyPatMat.redux@3924` (U1), `MatchReducer.matchCases@3634` (U1).
- mr14: `ConstraintHandling.fullLowerBound@174` (U1), `ConstraintHandling.fullUpperBound@182` (U1), `ConstraintHandling.fullBounds@194` (U1), `ConstraintHandling.approximation@576` (U1).
- mr22: `TypeComparer.recur.monitoredIsSubType@257` (U1), `TypeComparer.recur.monitoredIsSubType.apply@273` (U1), `TypeComparer.recur.firstTry@298` (U1), `TypeComparer.recur.restore@1622` (U1).

Each is owned once, by its unit: the match reducer names them by these node ids and owns none.

## Equality's callers: the unit consolidating equality

Row 8 is in U1, which consolidates equality: `is_same` (src/typer/subtype.rs 764) is deleted there and its 36 call lines move to dotty's `isSameType` with its rollback; `is_same_type` (src/typer/expr.rs 7428) and its 5 call lines move with it.

- `is_same` (36): src/typer/anon.rs:1910, src/typer/anon.rs:1913, src/typer/anon.rs:1994, src/typer/check.rs:4848, src/typer/check.rs:8830, src/typer/check.rs:8831, src/typer/check.rs:9929, src/typer/check.rs:9970, src/typer/check.rs:11161, src/typer/implicits.rs:1176, src/typer/implicits.rs:4503, src/typer/loader/javaclass.rs:1828, src/typer/matchtypes.rs:586, src/typer/matchtypes.rs:1077, src/typer/matchtypes.rs:1102, src/typer/members.rs:2383, src/typer/members.rs:2384, src/typer/members.rs:2389, src/typer/members.rs:2733, src/typer/members.rs:2776, src/typer/members.rs:2934, src/typer/pat.rs:183, src/typer/pat.rs:186, src/typer/quoted.rs:1131, src/typer/resolve.rs:9577, src/typer/resolve.rs:9657, src/typer/resolve.rs:9671, src/typer/site.rs:272, src/typer/subtype.rs:1524, src/typer/subtype.rs:1601, src/typer/subtype.rs:2011, src/typer/subtype.rs:2445, src/typer/subtype.rs:2452, src/typer/tostring.rs:218, src/typer/tostring.rs:222, src/typer/tostring.rs:235.
- `is_same_type` (5): src/typer/expr.rs:7264, src/typer/expr.rs:7288, src/typer/expr.rs:7294, src/typer/expr.rs:7323, src/typer/expr.rs:7338.

## The other units, by owner

### a consumer outside the programme (103 units, 104 definitions)

- U8 (2): PlainPrinter.toText@223 PlainPrinter.toText@828
- U47 (1): Applications.Application.init@645
- U48 (1): Applications.extMethodApply@2969
- U49 (1): Applications.harmonic@2945
- U50 (1): Applications.saysNotFound@1709
- U51 (1): Applications.typedApply.realApply.maybeAddInsertedApplyNote@1396
- U52 (1): Applications.typedApply.realApply.maybePatchBadParensForImplicit@1416
- U53 (1): Applications.typedApply.realApply.tryWithImplicitOnQualifier@1373
- U54 (1): Applications.typedUnApply.followTypeAlias@1751
- U55 (1): Applications.typedUnApply.reportErrors@1735
- U58 (1): Applications.typedUnApply.trySelectUnapply@1780
- U68 (1): Applications.typedUnApply@1717
- U72 (1): Checking.checkEnumCaseRefsLegal.checkEnumCaseOrDefault.check.allowAccess@1642
- U73 (1): Constants$.Constant.convertTo.classBound@152
- U80 (1): Contexts$.ExploreContextPool.fresh@994
- U81 (1): Contexts$.FreshContext$.initial@771
- U83 (1): Contexts$.FreshContext.setExploreTyperState@679
- U84 (1): Contexts$.FreshContext.setFreshGADTBounds@692
- U85 (1): Contexts$.FreshContext.setReporter@681
- U86 (1): Contexts$.FreshTSContextPool.fresh@990
- U87 (1): Contexts$.TSContextPool.next@984
- U88 (1): Contexts$.exploreInFreshCtx@827
- U91 (1): ErrorReporting$.Errors.whyNoMatchStr@213
- U92 (1): ImplicitRunInfo.computeIScope.collectParts$.traverse@661
- U93 (1): Implicits$.ImplicitRefs.filterMatching.candidateKind@130
- U94 (1): Implicits$.ImplicitRefs.filterMatching.tryCandidate@256
- U97 (1): Implicits$.NoMatchingImplicits.clarify.apply@503
- U98 (1): Implicits$.NoMatchingImplicits.clarify.mapArgs@513
- U99 (1): Implicits$.NoMatchingImplicits.clarify@498
- U101 (1): Implicits.ImplicitSearch.searchImplicit@1700
- U102 (1): Implicits.ImplicitSearch.bestImplicit@1813
- U103 (1): Implicits.ImplicitSearch.searchImplicit.disambiguate.exploreState@1428
- U105 (1): Implicits.ImplicitSearch.searchImplicit.negateIfNot@1533
- U106 (1): Implicits.typedImplicit@1183
- U107 (1): Implicits.ImplicitSearch.tryImplicit@1313
- U108 (1): Implicits.inferImplicit@1113
- U109 (1): Implicits.inferView@902
- U130 (1): InlineReducer.reduceInlineMatch.reduceCase@380
- U131 (1): InlineReducer.reduceInlineMatch.reducePattern.addTypeBindings@275
- U132 (1): InlineReducer.reduceInlineMatch.reducePattern.registerAsGadtSyms@281
- U133 (1): Inliner.InlineTyper.typedApply@941
- U134 (1): Inliner.InlineTyper.typedIdent@877
- U135 (1): Inliner.InlineTyper.typedSelect@888
- U136 (1): Inliner.InlineTyper.typedTypeApply@948
- U137 (1): Phases$.Phase.runOn@397
- U138 (1): Inlines$.Intrinsics$.compileForErrors@355
- U141 (1): Message$.Seen.explanation@171
- U142 (1): Message$.Seen.explanations.needsExplanation@216
- U143 (1): Migrations.typedAsFunction@56
- U147 (1): Namer.prepareRhsCtx@2274
- U148 (1): NamerOps$.linkConstructorParams@296
- U149 (1): NamerOps$.linkConstructorParams@281
- U150 (1): Nullables$.postProcessByNameArgs.postProcess@601
- U151 (1): PostTyper.PostTyperTransformer.transform@480
- U153 (1): QuotesAndSplices.typedSplicePattern@110
- U154 (1): RefinedPrinter.idText@964
- U155 (1): Reporter.issueUnconfigured@165
- U156 (1): Run.compileUnits.runPhases@364
- U157 (1): Run.rootContext@561
- U158 (1): SpaceEngine$.satisfiable@796
- U159 (1): SpaceEngine$.signature@565
- U160 (1): SymDenotations$.ClassDenotation.baseTypeOf.record@2249
- U161 (1): Symbols$.newPatternBoundSymbol@796
- U162 (1): Synthesizer.synthesizedClassTag.instArg.isGroundConstr@52
- U164 (1): Synthesizer.synthesizedClassTag.instArg@33
- U165 (1): TreeChecker.check@113
- U166 (1): TypeAssigner.assignType@467
- U167 (1): TypeAssigner.assignType@479
- U168 (1): TypeAssigner.assignType@540
- U174 (1): TypeMismatch.msg.reported$.apply@331
- U182 (1): TypeTestsCasts$.interceptTypeApply.interceptWith.transformIsInstanceOf@203
- U183 (1): TypeTestsCasts$.whyUncheckable.typeArgsDeterminable@77
- U184 (1): Typer$.assertPositioned@74
- U185 (1): Typer$.tryEither@134
- U186 (1): Typer.adapt1.adaptNoArgsImplicitMethod.addImplicitArgs.implicitArgs.tryConstrainResult@4561
- U187 (1): Typer.adapt1.adaptNoArgsImplicitMethod.addImplicitArgs@4518
- U188 (1): Typer.adapt1.adaptNoArgsImplicitMethod@4504
- U189 (1): Typer.checkEqualityEvidence@5233
- U190 (1): Typer.insertGadtCast@5344
- U191 (1): Typer.adapt1.adaptNoArgsOther@4789
- U192 (1): Typer.adapt@4403
- U193 (1): Typer.typedAssign@1430
- U194 (1): Typer.checkDeprecatedAssignmentSyntax@3763
- U196 (1): Typer.decomposeProtoFunction@1677
- U197 (1): Typer.indexPattern.transform@2348
- U198 (1): Typer.tryExtensionOrConversion.tryExtension.pick@4298
- U199 (1): Typer.tryExtensionOrConversion.tryExtension@4280
- U200 (1): Typer.tryExtensionOrConversion@4274
- U201 (1): Typer.typedAlternative@2984
- U203 (1): Typer.typedCBSelect.tryAlts@1028
- U204 (1): Typer.typedCBSelect@993
- U205 (1): Typer.typedCase.caseRest@2381
- U206 (1): Typer.typedCase@2377
- U207 (1): Typer.typedDefDef@3110
- U208 (1): Typer.typedFunctionValue.isConstrainedByFunctionType@1971
- U209 (1): Typer.typedFunctionValue@1850
- U210 (1): Typer.typedMatch.isMatchTypeShaped@2204
- U211 (1): Typer.typedSelectWithAdapt.tryExt@885
- U212 (1): Typer.typedSelectWithAdapt.tryGadt@892
- U213 (1): Typer.typedTypeCase.caseRest@2420
- U214 (1): Typer.typedTypeCase@2419
- U215 (1): Typer.typedUnadapted@3791
- U221 (1): YCheckPositions.checkPostCondition.traverse@27

### apart from U1, outside the programme (11 units, 11 definitions)

- U56 (1): Applications.typedUnApply.trySelectUnapply.tryWithName.tryWithTypeArgs@1818
- U57 (1): Applications.typedUnApply.trySelectUnapply.tryWithName@1782
- U77 (1): Contexts$.Context.freshOver@514
- U78 (1): Contexts$.FreshContext.setGadtState@688
- U79 (1): Contexts$.Context.thisCallArgContext@435
- U82 (1): Contexts$.FreshContext.init@624
- U89 (1): Contexts$.runWithOwner@851
- U144 (1): MissingImplicitArgument.msg.userDefinedAmbiguousImplicitMsg@3171
- U145 (1): Namer.Completer.complete.levels@864
- U146 (1): Namer.Completer.complete@862
- U202 (1): Typer.typedCBSelect.tryAlts.current@1035

### below U1, outside the programme (6 units, 6 definitions)

- U9 (1): Contexts$.Context.typerState@147
- U10 (1): Contexts$.FreshContext.typerState@603
- U16 (1): Contexts$.Context.gadtState@149
- U17 (1): Contexts$.FreshContext.gadtState@606
- U18 (1): Contexts$.FreshContext.setTyperState@674
- U19 (1): Contexts$.Context.withTyperState@520

### the programme: a reader above U1 (73 units, 89 definitions)

- U2 (7): ProtoTypes$.wildApprox.approxAnd@1019 ProtoTypes$.wildApprox.approxOr@1031 ProtoTypes$.wildApprox.approxPoly@1005 ProtoTypes$.wildApprox.unconstrainedApprox@1004 ProtoTypes$.wildApprox.wildApproxBounds@1001 ProtoTypes$.wildApprox.wildArgs@978 ProtoTypes$.wildApprox@968
- U3 (4): PatternTypeConstrainer.constrainPatternType.constrainUpcasted.tryGadtBounds@136 PatternTypeConstrainer.constrainPatternType.constrainUpcasted.trySuperType@147 PatternTypeConstrainer.constrainPatternType.constrainUpcasted@99 PatternTypeConstrainer.constrainPatternType@76
- U4 (4): ProtoTypes$.PolyProto.deepenProto@755 ProtoTypes$.PolyProto.deepenProtoTrans@758 ProtoTypes$.PolyProto.derivedPolyProto@739 ProtoTypes$.PolyProto.ignoreSelectionProto@761
- U5 (3): ProtoTypes$.SelectionProto.deepenProto@300 ProtoTypes$.SelectionProto.deepenProtoTrans@303 ProtoTypes$.SelectionProto.derivedSelectionProto@287
- U6 (3): ProtoTypes$.ViewProto.deepenProto@701 ProtoTypes$.ViewProto.deepenProtoTrans@704 ProtoTypes$.ViewProto.derivedViewProto@686
- U11 (1): ProtoTypes$.Compatibility.constrainResult.constFoldException@124
- U12 (1): ProtoTypes$.Compatibility.disregardProto@80
- U41 (1): ProtoTypes$.Compatibility.necessarilyCompatible@51
- U42 (1): ProtoTypes$.FunProto.typedArg@556
- U43 (1): ProtoTypes$.Compatibility.constrainResult@86
- U44 (1): Types$.TypeBounds.|@5771
- U45 (1): ProtoTypes$.wildApprox@1081
- U46 (1): ProtoTypes$.Compatibility.constrainResult@122
- U59 (1): Inferencing$.fullyDefinedType@44
- U60 (1): Inferencing$.variances.accu$.apply@561
- U61 (1): Inferencing$.variances.propagate@578
- U62 (1): Inferencing$.variances@555
- U63 (1): Inferencing$.maximizeType@489
- U64 (1): PatternTypeConstrainer.constrainSimplePatternType@229
- U65 (1): PatternTypeConstrainer.constrainPatternType.tryConstrainSimplePatternType@91
- U66 (1): PatternTypeConstrainer.constrainPatternType.dealiasDropNonmoduleRefs@161
- U67 (1): TypeComparer$.constrainPatternType@3564
- U69 (1): TypeComparer$.andType@3520
- U70 (1): TypeComparer$.dropTransparentTraits@3561
- U71 (1): Applications.widenEnumCase@1689
- U74 (1): ConstraintHandling.LevelAvoidMap.toAvoid@203
- U75 (1): ConstraintHandling.fixLevels.needsLeveling.apply@528
- U90 (1): TypeComparer$.explained@3570
- U95 (1): Implicits$.ImplicitRefs.filterMatching@123
- U96 (1): Implicits$.ContextualImplicits.uncachedEligible@359
- U100 (1): Implicits.ImplicitSearch.wildProto@1287
- U104 (1): Implicits.ImplicitSearch.searchImplicit.disambiguate@1406
- U110 (1): Inferencing$.ApproximateGadtAccumulator.apply@317
- U111 (1): Inferencing$.canDefineFurther@36
- U112 (1): Inferencing$.couldInstantiateTypeVar.argsInResult@109
- U113 (1): Inferencing$.couldInstantiateTypeVar@99
- U114 (1): TypeComparer$.approximation@3540
- U115 (1): Inferencing$.replaceSingletons.traverse@346
- U116 (1): Inferencing$.tvarsInParams.boundVars@392
- U117 (1): Inferencing$.tvarsInParams@391
- U118 (1): TypeComparer$.isSameTypeWhenFrozen@3485
- U119 (1): Types$.Type.frozen_=:=@1217
- U120 (1): Inferencing.constrainIfDependentParamRef@843
- U121 (1): Inferencing.instantiateTypeVars.constraint@716
- U122 (1): Inferencing.instantiateTypeVars.doInstantiate.tryInstantiate@813
- U123 (1): Inferencing.instantiateTypeVars.doInstantiate@810
- U124 (1): Inferencing.instantiateTypeVars.filterByDeps.step.aboveOK@762
- U125 (1): Inferencing.instantiateTypeVars.filterByDeps.step.belowOK@763
- U126 (1): Inferencing.instantiateTypeVars.filterByDeps.step@760
- U127 (1): Inferencing.instantiateTypeVars.filterByDeps@757
- U128 (1): Inferencing.instantiateTypeVars@713
- U129 (1): Inferencing.interpolateTypeVars@664
- U139 (1): MatchReducer.matchCases.instantiateParams.apply@3667
- U140 (1): MatchReducer.matchCases.instantiateParamsSpec.apply@3677
- U152 (1): ProtoTypes$.constrained@846
- U163 (1): TypeComparer$.fullLowerBound@3549
- U169 (1): TypeComparer$.explaining@3573
- U170 (1): TypeComparer.necessaryGadtConstraint@2175
- U171 (1): TypeComparer$.necessaryGadtConstraint@3567
- U172 (1): TypeComparer$.testSubType@3482
- U173 (1): TypeComparer.lubArgs@2624
- U175 (1): TypeOps$.avoid.apply@571
- U176 (1): TypeOps$.boundsViolations.checkOverlapsBounds.check@688
- U177 (1): TypeOps$.boundsViolations.checkOverlapsBounds.narrowBound@672
- U178 (1): TypeOps$.instantiateToSubType.instantiate@953
- U179 (1): TypeOps$.instantiateToSubType.parentQualify@949
- U180 (1): TypeOps$.instantiateToSubType@788
- U181 (1): TypeOps$.refineUsingParent@762
- U195 (1): Types$.Type.findFunctionType@1894
- U216 (1): Types$.Type.recoverable_&@1322
- U217 (1): Types$.NamedType.argDenot@2577
- U218 (1): Types$.Type.findMember.goParam@979
- U219 (1): Types$.Type.isMatchableBound@703

### the programme: apart from U1 (2 units, 2 definitions)

- U76 (1): ConstraintHandling.location@423
- U220 (1): Types$.TypeVar$.apply@5216

### the programme: below U1, lands with or before it (25 units, 26 definitions)

- U7 (2): Types$.MatchTypeCaseSpec$.tryConvertToSpecPattern.rec@5468 Types$.MatchTypeCaseSpec$.tryConvertToSpecPattern.recArgPatterns@5545
- U13 (1): ConstraintHandling.constraint@36
- U14 (1): ConstraintHandling.addOneBound.sanitize@300
- U15 (1): ConstraintHandling.constraint_=@37
- U20 (1): ConstraintHandling.isSub@33
- U21 (1): ConstraintHandling.addLess.description@406
- U22 (1): ConstraintHandling.constr@31
- U23 (1): ConstraintHandling.isSame@34
- U24 (1): ConstraintHandling.fixLevels.needsFix@518
- U25 (1): ConstraintHandling.fixLevels.levelAvoid.toAvoid@555
- U26 (1): ConstraintHandling.fixLevels.levelAvoid@553
- U27 (1): ConstraintHandling.fixLevels.needsLeveling@525
- U28 (1): ConstraintHandling.fixLevels@516
- U29 (1): Types$.TypeVar.resetInst@5078
- U30 (1): ConstraintHandling.hardenUnions@709
- U31 (1): ConstraintHandling.widenIrreducible@643
- U32 (1): MatchReducer.matchCases.instantiateParamsSpec@3674
- U33 (1): Types$.MatchTypeCaseSpec$.tryConvertToSpecPattern@5465
- U34 (1): Types$.MatchTypeCaseSpec$.analyze@5410
- U35 (1): ConstraintHandling.addBoundTransitively.description@391
- U36 (1): ConstraintHandling.addBoundTransitively.msg@394
- U37 (1): ConstraintHandling.addConstraint.description@879
- U38 (1): ConstraintHandling.addConstraint.kindCompatible@871
- U39 (1): ConstraintHandling.checkPropagated.check@904
- U40 (1): TypeComparer.typeVarInstance@137

The owners by rule O (units.py): a unit above U1 holding an entry or a definition of the programme's files is the programme's (its readers' unit: programme section 4; each lands after U1, in its own commit or several together, its deleting commit named by its unit); a unit above U1 elsewhere is a consumer outside the programme, which calls U1 through its API (the boundary contract: TypeComparer's entries, the typer state's fork, commit and snapshot, TypeVar's instance) and is a row of the consumer ledger (`tests/constraint/ledger/consumers.md`); a unit below U1 lands with or before it.

## The boundaries: where the graph stops

964 names resolve only outside the universe (`boundaries.tsv`: calls, contract class, the universe names its definitions name, places). The contract that replaces following each class:

| class | names | of them re-entering (one level) | contract |
|---|---|---|---|
| the type layer | 244 | 105 | a pure function of the type and the context: it reads the constraint only through TypeVar's instance and the constraint's entries (the read primitives of the store contract, C0 observation 4), never writes it; where it names a universe definition (re-entering) it enters the relation through that definition, which is in the graph |
| the typer outside the programme | 177 | 102 | typing: runs in the context it is given, forks its own typer states (Typer's `tryEither`, the implicit search) and enters the relation through the comparer's entries; the consumer ledger's rows |
| symbols and denotations | 156 | 35 | symbol and denotation queries; a denotation's info may be computed on demand (completion: the Namer's boundary), never writing the constraint of the asking state |
| utilities and the rest | 130 | 46 | collections, positions, names, statistics: no store access |
| contexts, modes and settings | 106 | 26 | context accessors and modes; `fresh`, `setNewTyperState`, `withTyperState` are the typer state's fork (C0 observations 1, 6) |
| trees | 91 | 34 | tree construction and traversal: no store access |
| phases | 82 | 31 | phase transformers: after typing, no constraint |
| reporting and printing | 68 | 25 | messages and printers: read the constraint for display only |
| capture checking (the named boundary) | 30 | 7 | `makeVarState`, `subCaptures`; the frozen decision selecting a closed state (TC 2926 onward): a named boundary, not a unit |
| inlining and macros | 21 | 10 | inlining and macro expansion: typing under the caller's typer state (the inliner's boundary); its own constraint use goes through the comparer's entries |

