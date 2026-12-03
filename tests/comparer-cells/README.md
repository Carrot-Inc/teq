# The comparer's restore operations and the programs that hold them

The comparer's state (`ComparerState`, and the Worker's fields that a comparison, a member lookup or a match reduction
sets and gives back) is restored by operations of its own: a give-back, a pop, a decrement, a rollback. A program holds
such an operation when, with the operation removed, its output changes. This directory removes each one and says which
program holds it, or that none does.

- `plants.patch`: measuring code, never landed. Applied to the sources, each plant removes one operation when
  `TEQ_PLANT_RESTORE=<plant>` names it, and an unknown name is refused. With no plant named the binary is the head's.
  `TEQ_PLANT_FIRED=1` prints, at each power of two, how often each operation changed the state at its site: a decrement
  or a pop made, a give-back of a value other than the one in place, a rollback of a trail that grew.
- `probe.sh <new dir>`: a worktree of HEAD at `<new dir>` with the patch applied, built in release there, or in
  `CARGO_TARGET_DIR`'s target where it is set. Against an existing target the build took 4 min 49 s on an eight; a
  new worktree's own target is a full build. It fails with git's own message when the patch no longer applies; the
  patch is then made again against the new sources, never forced.
- `plants.sh <probe>`: each row of `plants.tsv` pairs a plant with the program that holds it, a case of `tests/cases`
  or (`errors/<name>`) of `tests/errors`, judged by its suite's own runner at one worker and at eight. The program
  passes with no plant named and fails under its plant. Four runner calls a row; the six rows took 11 min 14 s on
  an eight.

The plants are the part's own control: they run before the Ready of a part that touches this state, and in the hosted
group if they fit there. They are not a gate line.

## Held

A plant that removes the operation at several sites is red when any one of them is held; its sites are not separated.
`case_binders` removes two (pat.rs's cases and matchtypes.rs's), and its program holds pat.rs's: the cell was green
under the plant before its pattern block was added. `kind_walk` removes six pops and `match_reducer` two.

| plant | the operation removed | held by |
|---|---|---|
| `singleton_no_decrement` | the singleton depth's decrement after a bound is followed (subtype.rs `bound_is_singleton`) | `comparer_restore_singleton_bound`: twenty deferred bounds checks in one body, each through two bounds; with the depth kept, the later ones fail |
| `case_binders` | a case's binders cut back at the case's end (pat.rs's cases; matchtypes.rs's cases, not held) | `comparer_restore_case_binders`: a later case binding a name an earlier case bound; with the binder kept, the name is not found |
| `frozen_nested_lookup` | a frozen comparison's rollback (subtype.rs `frozen_sub`) | `comparer_frozen_nested_lookup`: a variable used contravariantly and through a refinement's member, minimised; with the constraints kept, it is maximised and the ascription is refused |
| `lookup_cycle` | a member lookup's pop of the lookups under way (members.rs `leave_lookup`) | `errors/refinement_overload_kept`: with the lookups kept, a recursive refinement's member stays named and two ambiguous calls are no longer refused. The two cells named for it (`comparer_restore_lookup_cycle`, `comparer_recursive_member_reentry`) held nothing and were struck |
| `kind_walk` | the kind walk's pop of the references under way (check.rs's six kind queries) | `comparer_restore_kind_walk` |
| `match_reducer` | the reducer's pop of the reductions under way (matchtypes.rs `reduce_match`, `after_reduction`) | `comparer_restore_match_reducer` |

## Held by the corpus's equality with master alone

No program shows these operations. Each one was removed in turn over the 5,021 programs of `tests/cases` and
`tests/errors` that need no jar and are not of the JVM's platform, at the worker count each build picks for itself
(one for most): the built JavaScript and the diagnostics were compared with those of no plant named, and nothing
changed but the programs held above and one whose analysis output carries its timings
(`errors/type_params_before_completion_analysis`), which differs between two runs with no plant too. The count after each is what `TEQ_PLANT_FIRED=1` showed over the same programs, at least
that many times (each program counted to its last power of two). A cell that named one of these held nothing and was
struck; the operation is held only by the corpus building as master does.

- `alias_path_not_consumed`: the alias-as-path flag consumed at a comparison's entry (subtype.rs `is_sub`). Reached in
  3,920 programs at least 181,229 times; no observation changed.
- `necessary_not_restored_at_call`: `necessary_either` given back after a result is related to what is expected
  (apply.rs `constrain_result_by_expected`). Reached in 4,120 programs at least 178,414 times; no observation changed.
- `bounds_projection`: the bounds checks' projection count decremented after a deferred check (resolve.rs
  `check_deferred_bounds`). Reached in 463 programs at least 1,627 times; no observation changed.
- `unchecked_top`: a match type's scrutinee mark given back (matchtypes.rs `match_type_expr`). Reached in 132 programs
  at least 171 times; no observation changed.
- `merged_overload`: an intersection's pair popped after its overloaded set is merged (subtype.rs `merged_overload`).
  Reached in 16 programs at least 22 times; no observation changed.
- `same_level_no_decrement`: `isSameType`'s level decremented (expr.rs `is_same_type`). Reached in 10 programs at
  least 43 times; no observation changed.
- `lambda_levels`: the lambdas' levels cleared at an item's end (mod.rs `var_frame_end`). Reached in 8 programs at
  least 10 times; no observation changed.
- `path_approx`: a member's stand-in variable recorded for its path (members.rs `approx_member`). Reached in 4
  programs at least 76 times; no observation changed.
- `gadt_in_use`: a definition typed in its own place gives back the asking code's GADT bounds in use (context.rs
  `in_standing`). Reached in 1 program at least 2 times; no observation changed.
- `union_join`: the same give-back of `join_wild` and `soft_lub`. Reached in 1 program at least 2 times; no
  observation changed.
- `case_binders_inline`: the binders set aside around an inline expansion and given back after (inline.rs). Reached in
  1 program once; no observation changed.
- `same_type`: the same give-back of `sames`. Never reached with a held value.
- `simplifying_normal`: the same give-back of `simplifying_normal`. Never reached with a held value.
