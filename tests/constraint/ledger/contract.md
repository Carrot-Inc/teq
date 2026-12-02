# C0's operation and state contract (the programme's section 3(i))

The store dotty's constraint handling keeps, and the eight places where its use is not a plain commit-or-rollback, each
with dotty 3.8.4's lines (`git show 3.8.4:compiler/src/dotty/tools/dotc/<path>`), what it requires of any store, and
the infrastructure teq has today (master 1338326ca) mapped onto it. Any store form, dotty's persistent one or a trail,
is held to this contract; no form is chosen here. Abbreviations: CH ConstraintHandling, OC OrderingConstraint, TC
TypeComparer, TS TyperState, GC GadtConstraint (core/), PT ProtoTypes, Imp Implicits (typer/).

## The state a typer state holds (what a fork, a commit and a reset move)

dotty's `TyperState` (TS 47-130) holds: the constraint (an `OrderingConstraint`: per type lambda an entry array of
bounds or instances, the lower and upper ordering maps, the variance-sensitive dependency maps, the hard variables; OC
151-310), `ownedVars` (the type variables this state owns: their instantiation is permanent when made here, TS 87-95),
`upLevels` (a per-variable level map, the levels raised by `fixLevels`; its `Snapshot` is `(Constraint, TypeVars,
LevelMap)`, TS 29-44), the reporter, `isCommittable`, `isCommitted`, the `previous` (parent) state, and an `id`. The
GADT constraint is a second, separate state on the context (`gadtState`, GC 165-307), with its own symbol mapping and
its own constraint.

teq's counterpart is the trail (src/typer/subtype.rs 43-171: `snapshot` 79, `rollback` 93, `replay` 123, `instantiate`
163; mod.rs 558 `TVars`, 1022 `Undo`) under the attempts of src/typer/state.rs (`attempt` 1610, `close` 1630,
`retract` 1707, `set_aside` 1740, `restore` 1805) and the GADT facts on the Worker (subtype.rs 835 `gadt_known`).
teq keeps no per-variable level (`lambda_levels`, mod.rs 2177, is per lambda: row 2).

## The eight observations

| # | observation | dotty (3.8.4) | what any store must provide | teq today, mapped |
|---|---|---|---|---|
| 1 | an outer state read while an inner one lives | PT 511-548: `typedArgs` reads `passedTyperState.constraint` inside `protoTyperState` (`withUncommittedTyperState`), types an argument in the outer state's context and compares the cached argument's constraint (`oldConstraint`) | an older logical view selectable without losing the inner one: undo/redo switching or versioned views are acceptable; a single mutable current view is not | `ArgCache` (state.rs 383; TYPER-STATE.md 5.5): a cached typing promoted past the attempt (`Keep::Since`), adapted by `type_arg_as` (apply.rs); no outer view is read while the inner attempt is open |
| 2 | a merge after the parent changed: a semantic integration | TS 185-189 (`commit` merges when the target is not the parent), 222-265 (`mergeConstraintWith`: lambdas renamed where they conflict, domains, order, bounds and hardness incorporated, instances compared; `addToConstraint` through the comparer, TS 238) | integration of a child's domains, order, bounds, hardness and instances into a changed parent, the child's permanent instances kept; never assignment or replay of final values | `restore` (state.rs 1805) REPLAYS the set-aside trail (`self.replay(s.redo)`, subtype.rs 123): it re-applies the child's writes in order and does not integrate against a changed parent. Not this observation |
| 3 | `isCommittable`: level checking, hardening and ownership depend on it | CH 148-154 (`levelOK` skips the level check in a non-committable state); TC 537-542 (unions hardened only where committable); TS 234-238 | a logical mode on the state, read by the level check, the union hardening and the ownership rule | none; a logical mode suffices (the read) |
| 4 | `ownedVars`: a provisional instance against a permanent owned one | Types 5124-5136 (`instantiateWith`: a permanent instance where the creator state owns the variable, else provisional in the current state); TS 29-44 (`snapshot`/`resetTo` reset the instances of owned variables), 87-95, 288-302 | per variable, its owner state; an instance permanent when made by the owner, provisional elsewhere; a reset undoes the provisional ones only | an attempt's own variables keep their instances (state.rs 2081 `retract_trail`: a variable made past the attempt's position keeps its instance, loses its bounds; TYPER-STATE.md 4.2, 5.2); the attempt's position is the variable count, not an owner |
| 5 | `subsumes` across states | CH 763-780 (the pre, left and right views; a pre-domain parameter instantiated away in a branch is looked up in the pre view) | three constraint views alive at once, the pre-domain readable in each | none |
| 6 | `uncommittedAncestor`: re-enter the logical ancestor after intervening commits | TS 141-142; Contexts 523-524 (`withUncommittedTyperState`) | the ancestor chain of states with their committed flags, re-enterable | none (a stack offset into the trail is not it) |
| 7 | a retained state, merged later | Imp 1429-1432 (`exploreState` forks a candidate's retained `tstate` non-committably and `mergeConstraintWith` the other's); PT 525-548 (a cached argument's state reconciled) | a whole state kept beside the current one, its graph and local instances intact, merged semantically when combined | `SetAside` (state.rs 340, `set_aside` 1740: the attempt's journals taken out, its own instances staying) and the retained records (TYPER-STATE.md 4.2: the retained graph); put back by `restore`'s replay (observation 2) |
| 8 | the GADT constraint as a second view, restored and compared with the ordinary one | GC 19-43 (its own constraint, symbol mapping, reverse mapping), 276-291 (`restore`, `fresh`); TC 2115-2147 (`necessaryEither` snapshots, restores and compares both), 2188-2193 (`rollbackConstraintsUnless` restores both) | a distinct GADT view with its symbol mapping, saved, restored and compared together with the ordinary one | the GADT facts on the Worker (`gadt`, subtype.rs 835, 2223-2253), pushed and popped by the pattern typer; not saved or compared with the trail |

## The interface to the reporter (the programme's section 3 (iv))

dotty's `TyperState` is the constraint and the reporter together. The points where a state forks, commits or drops,
what the constraint does there and what the reporter is told, with teq's counterpart as the programme names it and
what teq's code at 1338326ca says, read at the lines given.

| point | dotty 3.8.4 | the constraint | the reporter is told | teq's counterpart as named | the code at 1338326ca |
|---|---|---|---|---|---|
| fork, committable | `TyperState.fresh` (TS 114-121: a `StoreReporter(this.reporter, fromTyperState = true)`); `setNewTyperState`; `withFreshTyperState` (Contexts 838-848); `tryEither` (Typer 134-147) | the parent's, shared until written; `upLevels` copied (TS 120) | a new buffering reporter whose outer is the parent's: its messages held, -Wconf applied at the flush | an attempt's `Mark` (state.rs): the trail, the variables, the diagnostics' length, the index | as named, and more: `Mark` (state.rs 319-328) holds `seq`, `outer`, `trail`, `vars`, `syms`, `diags`, `error_nodes`, `index`. No reporter is made: the diagnostics stay in the one list (`self.diags.items`), the attempt's being those past `Mark::diags` |
| fork, exploring | `explore` / `exploreInFreshCtx` (Contexts 823-833; `ExploreContextPool` 993-998): not committable | as above | an `ExploringReporter` (a StoreReporter without an outer, `fromTyperState = false`): never flushed, reset at the end (Contexts 832; ExploringReporter 12-24: the reset clears the buffer, not the counts it inherits) | the trail's `snapshot()` around a probe | as named: `snapshot` (subtype.rs 79-90) takes the trail's length and nothing of the diagnostics; what a probe reports stays unless the site removes it itself (the `drop` class below) |
| commit | `commit()` (TS 163-199) into the current context's state | AFTER the flush (TS 179): replaced where the target still holds the forked-from constraint, else `mergeConstraintWith` (TS 222-265); owned variables move; levels lowered (TS 190-193); gc | FIRST `reporter.flush()` (TS 179; Reporter 297): each buffered message reported to the target's reporter | an attempt kept: its diagnostics stay in place; a set-aside's `restore` (state.rs 1805) replays | as named: `close` (state.rs 1630-1632) ends the attempt, nothing moves (no flush: the diagnostics were never held apart); `restore` (state.rs 1805-1812) replays the trail (`self.replay(s.redo)`) and re-appends the set-aside diagnostics after the current ones (`late` re-based at state.rs 1808), a replay where dotty merges (observation 2) |
| what decides a commit | `hasErrors && !hasStickyErrors` (tryEither); `hasUnreportedMessages` (TS 169, Reporter 287); `errorsReported` through the outer chain (StoreReporter 46); the caller's predicate (`withFreshTyperState`'s `commit(result)`, Contexts 843) | none | the reporter answers; it decides nothing. What it answers from: the fork's own historical counts, kept apart from its buffer (Reporter 99, 186), so that `hasErrors` after a removal still answers true; and the conditional warnings it summarises (`unreportedWarnings`, aggregated before anything is buffered, Reporter 165-170), which `hasUnreportedMessages` counts and the flush carries to the target (Reporter 300-301) | `failed_since(mark)` (typer/mod.rs) | OTHERWISE for attempts: no count is kept apart from the list and no warning is summarised in an attempt (one list, read past a mark); `failed_since` (mod.rs 5154) takes a `(diagnostics length, error nodes)` pair from `failure_mark` (mod.rs 5150), not an attempt's `Mark`; an attempt's tests are `attempt_failed` (state.rs 1655), `attempt_failed_before` (1661) and `attempt_reported_error` (1678), which read the error nodes and the diagnostics past `Mark::diags` with the promoted ranges and late marks left out |
| drop | a fork not committed is abandoned; an exploring one is reset | discarded with the state | its buffered messages vanish, never reported | `retract(m)` (state.rs 1707): the trail taken back and the diagnostics since the mark dropped (`drop_diagnostics`) | as named, with two shapes beside it: `retract` (state.rs 1707-1727) drops the diagnostics past the mark (`drop_diagnostics`, 1592) except where a promoted range is kept (`retract_keeping_promoted`: the promoted diagnostics stay, relocated); `close_without_constraints` (state.rs 1733-1736) undoes the constraints and KEEPS the diagnostics (a failure reported where it happened), which dotty's fork has no form for (a commit without the constraint) |
| drop with a flush | an unapply's failed state: `reportErrors(tree, state)` (Applications 1735-1746) flushes `state.reporter`, or reports NotAnExtractor / ExtractorNotFound in place of its last error; the state is never committed | discarded, as a drop | the fork's buffered messages reported to the current reporter, its constraint not: the one place a drop reports | `retract(m)` drops both | OTHERWISE: `select_unapply` (overload.rs 2867-2933) tries the alternatives against the scrutinee's type and then a wildcard argument, each under a `snapshot` with its diagnostics dropped after (`drop_reported_since`, 2912) and its trail rolled back (2913); when both fail it renders the first failure afresh as an overload failure (2922-2925). No message of a failed try is reported |
| completion in its creation context | a member's completer keeps the context it was made in (`creationContext`, Namer 813-825) and completes there (`completeInCreationContext`, 1006-1018): a completion forced inside a fork (an overload's probe) runs in that context's typer state | the creation context's, not the forcing fork's | the creation context's reporter: its messages never enter the forcing fork's buffer | a definition typed on demand with the list of the place it was made (`where_made`, context.rs 555; `in_standing`, 68), what it wrote kept by the asking attempt's retraction (state.rs 13-20) | OTHERWISE in the order: what on-demand work for a definition made before the attempt wrote survives the attempt's retraction (`retract_keeping_promoted`, state.rs 2256-2269), in the one list at the place the asking typing had reached. A completion inside an overload attempt (the reporter's Step 0, case 43): scalac reports B's missing name, A's mismatch, B's mismatch; master an extra ambiguity, and A before B |
| snapshot / reset | `snapshot()` / `resetTo` (TS 34-45): the constraint, the owned variables, the levels | restored | nothing: a snapshot does not hold the reporter | the trail's `snapshot()` / `rollback()` (subtype.rs 46-171): no diagnostics touched | as named: `rollback_to` (subtype.rs 98-121) pops the trail's entries (instances, bounds, dependencies) and touches no diagnostic. Eight rollback sites remove diagnostics beside the rollback themselves (`state-calls.tsv`'s `drop` rows, rule S4: a truncation, a drain or a split of the diagnostics within eight lines): a drop written by hand around a reset |
| re-entry after a commit | `uncommittedAncestor` (TS 141-142); `withUncommittedTyperState` (Contexts 523), read by `typedArgs` (PT 509-515) | the nearest uncommitted ancestor's | that ancestor's reporter | none | none, as named |
| removal | `removeBufferedMessages` (StoreReporter 36-38): a caller takes a fork's messages | none | the buffer emptied into the caller's hands | `diags_cut_at` / `discard_diagnostics` (typer/mod.rs; state.rs 869) | OTHERWISE in part: `diags_cut_at` (state.rs 869-877) removes no diagnostic: it drops the late marks and clamps the promoted ranges for diagnostics about to leave; the removals are `discard_diagnostics` (mod.rs 5204: `diags_cut_at` then `discard_counted`, which drains them and takes their misses out of the loader's census), `drop_reported_since` (state.rs 861) and `drop_diagnostics_from` (state.rs 1581); `set_aside` (state.rs 1740) takes an attempt's diagnostics out into its `SetAside` (state.rs 340-350), kept for `restore` |

The contract the units keep: a commit flushes BEFORE the constraint is committed; a drop reports nothing except at an
unapply's failure (the row "drop with a flush"); a snapshot never touches the reporter; an exploring fork's messages
never reach any outer reporter. teq holds the last three by
construction of one list (a dropped attempt's diagnostics are truncated; a trail rollback touches none) except where a
site removes diagnostics by hand around a trail reset (the eight `drop` rows); the first has no counterpart, as teq has
no buffer to flush: an attempt's diagnostics are in the list from the moment they are made.

Rewriting buffered messages (`mapBufferedMessages`, Applications 1190, 1400, 1423) is the reporter's alone: no fork
point and no effect on the constraint. The table's points decide alike in a serial retry and at every worker count: a
build given to one worker decides each point as the table says. The read events (a fork's read of its counts, an outer
read through `errorsReported`, a count's delta, the first pending diagnostic) belong to the reporter's own contract:
where each is asked is the asker's, what it answers is the reporter's; this table names only the commit decision's own
reads.

## teq's call lines, classed into the operations they are

`tests/constraint/ledger/classify.py` scans every `.snapshot(`, `.rollback(`, `.set_aside(` and `.restore(` line under
src/typer and classes it by the rules in its docstring (S0-S3); `state-calls.tsv` is its output, checked by
`classify.py --check`. Master's classes (the scan's own summary line):

- `snapshot` 209: probe 90, transaction 77, alternatives 40, delegated 2 (unit tests' marks);
- `rollback` 243: probe 97, transaction 103, alternatives 42, delegated 1;
- `set_aside` 10: retained-attempt 9, inline-expansion-state 1 (the inliner's own expansion state, not the typer's);
- `restore` 11: retained-attempt-restored 8, interpreter-state 2, inline-expansion-state 1.

No line is unclassed. The reporter's column (rule S4): `rollback` 243: reset (diagnostics kept) 235, drop (takes back
diagnostics) 8; `snapshot` 209: reset 201, drop 8; `set_aside`: diagnostics taken out and kept 9; `restore`: put back 8. These are lexical counts of different operations: a probe is dotty's exploring fork that is
never committed (`TypeComparer.test`, `explore`), a transaction a fork committed on success
(`rollbackConstraintsUnless`, `tryEither`'s commit), alternatives `either`'s and the candidates' tries, a retained
attempt observation 7. None is a typer state fork by itself: a fork in dotty is also a reporter, an owner set and a
level map (above).

## What a store form owes (the read's two layers, for any form proposed later)

1. State operations: generated operation sequences over the observations above (insertion, ordering and unification
   at unequal levels, replacement, ordinary, frozen, eligibility and necessary queries, nested commit and rollback, a
   changed-parent merge, a retained state restored, a live outer read, equality's failure and exception), each
   compared on the normalised full bounds, reachability, instances and permanence, levels and hardness, and both
   constraints after each operation.
2. Compiler programs: tests/constraint/ (its README.md), exact normalised inferred types across producers and clients.
