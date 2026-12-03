//! The comparer's own state: what a subtype comparison, and the member lookups and match reductions it runs, set,
//! save and restore around their own calls, held apart from the rest of the Worker as dotty's `TypeComparer` holds
//! its own (`TypeComparer.scala` and `ConstraintHandling.scala` at the tag 3.8.4). The Worker holds one
//! (`Worker::cmp`); each field keeps the class it had on the Worker in `context::worker_fields!`, which a definition
//! typed in its own place reads.

use super::*;

/// The comparison's own state, each field with its counterpart in dotty's comparer at the tag:
/// - `necessary_either`: `myNecessaryConstraintsOnly` (ConstraintHandling 75), set and restored by `necessarySubType`
///   (TypeComparer 152-156);
/// - `same_level`, `sames`: `sameLevel` and `sames` (TypeComparer 185, 191; `isSameType`, 2463-2478);
/// - `case_binders`: `caseLambda` (ConstraintHandling 47), the binders a match case may still constrain;
/// - `held_through_bound`: a result flag of the comparison, as `GADTused` and `opaquesUsed` are (TypeComparer 74, 77),
///   which `testSubType` reads (158-164).
pub struct ComparerState {
    /// The type variables of the match type case being resolved, by name.
    pub case_binders: Vec<(Name, TypeId)>,
    /// Relating an application's result to what is expected (`constrain_result_by_expected`): an
    /// intersection of open types conforms through either part, and when both do, only what both
    /// imply is kept, as dotc's `necessaryEither` under `Mode.ConstrainResult`.
    pub necessary_either: bool,
    /// `TypeComparer.isSameType`'s nesting (`sameLevel`) and the successes it keeps from level 3 (`sames`).
    pub same_level: u32,
    pub sames: Option<FxMap<TypeId, TypeId>>,
    /// How many refinements held by a type parameter's bound alone: the member a refinement of the bound declares,
    /// where no refinement written on the type and no class's member held (`refinement_holds`). A comparison's
    /// caller reads it before and after to learn that the comparison held that way (`pat.rs`).
    pub(super) held_through_bound: u64,
}
