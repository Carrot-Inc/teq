//! The state of an attempt: a typing that may be abandoned
//! begins with `attempt`, which takes its position in every journal the typing writes, and ends
//! with `close` (the attempt stands: what it wrote is the enclosing attempt's), `retract` (what it
//! wrote goes, but for what is not its own) or `set_aside` (what it wrote is taken out, for
//! `restore` to put back after another attempt was tried). Attempts nest as marks on a stack do:
//! the one that ends is the innermost open one.
//!
//! The journals most attempts write (the trail, the diagnostics, the index's records and the
//! unused-import marks) are marked when the attempt begins; the ones written rarely (`Rare`) at
//! their first write inside it (`note_rare`), so that an attempt that writes none of them costs
//! nothing there.
//!
//! What is not the attempt's own survives a retraction:
//! - the instance the attempt gave a type variable made inside it, as dotty makes an instance
//!   permanent where the variable's owning state made it (`TypeVar.instantiateWith`), so that a
//!   tree the attempt typed and something keeps names no variable the rollback reopened; the
//!   bounds the attempt put on such a variable go, as they lived in dotty's dropped constraint;
//! - what work done on demand for a definition made before the attempt began wrote (a body typed
//!   for an inferred signature, a signature, an inline definition's check): that definition's, as
//!   dotty completes a symbol in its creation context, whatever becomes of the attempt that asked.

use super::index::{Recorded, Taken};
use super::resolve::DeferredBound;
use super::space::DeferredMatch;
use super::{InfoMessage, Redo, Undo, Worker};
use crate::source::Diagnostic;

/// The journals an attempt marks lazily.
#[derive(Clone, Copy)]
pub(super) enum Rare {
    Infos = 0,
    DeferredMatches = 1,
    DeferredBounds = 2,
    /// The nodes rewritten in place, each with its prior value.
    Rewrites = 3,
    /// The plain inline calls typed as calls, for the later expansion phase.
    Pending = 4,
}

const RARE: usize = 5;
const UNTAKEN: u32 = u32::MAX;

/// A given an extension's prefix resolved (`apply::prefix_holds`): its zonked target type, the
/// parameter it was resolved for where that target was open, its tree and type, and its attempt set
/// aside for the application to take.
pub(super) type Inferred = (crate::types::TypeId, Option<crate::types::SymId>, crate::tir::TExprId, crate::types::TypeId, SetAside);

/// The attempts under way, and the journal ranges work done on demand inside them wrote.
#[derive(Default)]
pub struct Attempts {
    /// How many attempts began: the last one's sequence number.
    seq: u32,
    /// The sequence number of the innermost open attempt, 0 outside every attempt.
    open: u32,
    /// The open attempts, innermost last, with their positions in the rarely written journals.
    stack: Vec<Open>,
    /// The ranges of the journals written by work done on demand inside an open attempt, each
    /// with the symbol count bound of its definition: kept by the retraction of an attempt that
    /// began after the definition was made.
    promoted: Vec<Promoted>,
    /// The nodes rewritten or retyped in place inside an open attempt, each with what it was
    /// before: a retraction puts it back, since the node may be one something retains (an
    /// argument an attempt cached, `ArgCache`).
    rewrites: Vec<Rewrite>,
    /// The plain inline calls typed as calls whose expansion waits for the later phase,
    /// in the order they were typed: arguments before calls.
    pending: Vec<PendingInline>,
    /// How many flushes of `pending` are under way: the later phase, whose errors are no
    /// attempt's verdict.
    flushing: u32,
    /// The givens a probe of an extension's using clauses resolved, by their zonked target type,
    /// for the application that follows to take instead of resolving them again (dotty resolves
    /// a candidate's inferred arguments once): `Worker::inferred_hit`.
    pub(super) inferred: Vec<Inferred>,
    /// The application `inferred` is for: the extension's symbol and the depth of applications
    /// it is applied at (`Worker::app_depth`), so that no nested application takes them.
    pub inferred_for: Option<(crate::types::SymId, u32)>,
    /// The `if`s, by their condition, whose taken branch waits for their conditions' calls
    /// (`Worker::mark_taken_branch`).
    pub fold_later: Vec<(crate::tir::TExprId, crate::tir::TExprId)>,
    /// The tuple indexes over pending calls of constant types, by the index, the block that
    /// evaluates it before the element it reads and the element's read: the index dropped once
    /// the expansions leave it a constant (`Worker::fold_indexes_later`).
    pub index_later: Vec<(crate::tir::TExprId, crate::tir::TExprId, crate::tir::TExprId)>,
    /// Set while a constant is read off a tree whose pending calls stand for their types
    /// (`Worker::fold_by_pending_types`).
    pub by_pending_types: bool,
    /// How many inline givens expanded where a search finds them (transparent ones) have their
    /// using arguments resolved now (`Worker::try_given`): a plain inline given found for one is
    /// expanded at once, after the pending calls typed before it, and one whose expansion fails,
    /// late or not, is no instance of its own search, as where every given expanded as typed.
    pub given_args: u32,
    /// Whether a copy of a typed tree is under way (`Worker::copy_expr`), which expanded the
    /// tree's pending calls when it began.
    pub copying: bool,
    /// How many times work done on demand began inside an attempt (`promote_begin`).
    demanded: u32,
    /// The positions of the diagnostics an open attempt holds that scalac reports only in its
    /// `Inlining` phase (a `compiletime.error` inside a transparent expansion typed at typing
    /// time): reported, but no reason for the attempt to fail.
    late: Vec<u32>,
}

fn flush_trace() -> bool {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *ON.get_or_init(|| std::env::var_os("TEQ_FLUSH_TRACE").is_some())
}


/// A plain inline call typed as a call, with what its expansion needs of the call site; the
/// call taken out once an expansion that reads it as an argument expanded it first
/// (`expand_pending_in`).
pub(super) struct PendingInline {
    pub(super) node: crate::tir::TExprId,
    /// The call's type as the typing gave it.
    pub(super) typed_as: crate::types::TypeId,
    pub(super) call: Option<PendingCall>,
    /// The last attempt's sequence number when the call was typed: an attempt begun after it
    /// keeps the call's expansion ahead of the later phase (`Worker::expand_pending_in`).
    seq: u32,
    /// What that expansion reported while typing: reported at the flush of the call's unit, where
    /// the later phase reports it (`Worker::release_held`), so that no typing in between takes it
    /// as its own (an attempt's verdict, an argument the retry on the qualifier reuses, a quiet
    /// typing that drops what it reported); a retraction that puts the call back pending takes it.
    pub(super) held: Vec<crate::source::Diagnostic>,
    /// Where the inlining phase reaches the call: its file, the member whose tree holds it and
    /// its place in the typing of that member (`Worker::walk_place`).
    pub(super) place: super::inlining::WalkOrder,
}

/// What the expansion of a pending call needs of its site.
impl PendingCall {
    /// The validator's read of a kept call (`merge::validate`): the ids the merge's walk renumbers, read
    /// apart from it; the signature and the environment are records of their own, the walk's; the site's facts
    /// and the bodies under way are emptied where the call is kept (`kept_clean`). The mark of a comprehension's
    /// trailing `map` is the one field with ids that is not read: the rule that reads it
    /// (`Worker::transform_inlined_map`) compares its nodes with the call's, and the two are settled together.
    pub(super) fn left_ids(&self, v: &super::merge::validate::Left) {
        let PendingCall {
            call,
            subst,
            args,
            arg_types,
            ret_ty,
            expected,
            recv_type,
            owners,
            outer_locals,
            for_map: _,
            gadt: _,
            tree_owner, bodies_in_progress: _,
            sig: _, span: _, env: _, body_node: _, of_bodies: _, owner: _, completing: _, at_end: _,
            recv_this_written: _,
        } = self;
        if let Some((c, _)) = tree_owner.and_then(|o| o.statement) { v.class(c); }
        let super::apply::MethodCall { recv, sym, owner_subst, ext_recv, prefix, refined: _ } = call;
        recv.iter().for_each(|&e| v.expr(e));
        v.sym(*sym);
        for &(p, t) in owner_subst.iter().chain(subst.iter()) {
            v.tparam(p);
            v.ty(t);
        }
        if let Some((e, t)) = *ext_recv {
            v.expr(e);
            v.ty(t);
        }
        prefix.iter().chain(expected.iter()).chain(recv_type.iter()).for_each(|&t| v.ty(t));
        v.ty(*ret_ty);
        args.iter().for_each(|&e| v.expr(e));
        for &(e, t) in arg_types.iter() {
            v.expr(e);
            v.ty(t);
        }
        for o in owners.iter() {
            match *o {
                super::site::SiteOwner::Sym(s) => v.sym(s),
                super::site::SiteOwner::Dummy(c) => v.class(c),
                super::site::SiteOwner::Binder(_, _) | super::site::SiteOwner::PatternTemp(_) | super::site::SiteOwner::Lambda(_) => {}
            }
        }
        outer_locals.iter().flatten().for_each(|&s| v.sym(s));
    }

    /// Whether a kept call holds none of its site's facts and none of the bodies that were under way: both are
    /// taken where the call is kept, and neither is renumbered.
    pub(super) fn kept_clean(&self) -> bool {
        self.gadt.is_empty() && self.bodies_in_progress.is_empty()
    }
}

#[derive(Clone)]
pub(super) struct PendingCall {
    pub(super) call: super::apply::MethodCall,
    pub(super) sig: std::sync::Arc<crate::symbols::MethodSig>,
    pub(super) subst: crate::types::Subst,
    pub(super) args: Vec<crate::tir::TExprId>,
    pub(super) arg_types: Vec<(crate::tir::TExprId, crate::types::TypeId)>,
    pub(super) ret_ty: crate::types::TypeId,
    pub(super) span: crate::source::Span,
    pub(super) expected: Option<crate::types::TypeId>,
    pub(super) env: std::sync::Arc<super::Env>,
    /// The typer's GADT bounds at the call, which an expansion within the typing reads; none for
    /// a call kept for the inlining phase, which runs outside the typer's state as dotty's does
    /// (its context holds no GADT constraint: `summonInline[TC[A]]` under a case that bounds `A`
    /// finds nothing, `out/phase/probes/gadt_summon`).
    pub(super) gadt: Vec<(crate::types::TParamId, crate::types::TypeId, i8)>,
    pub(super) body_node: Option<super::BodyNode>,
    pub(super) of_bodies: bool,
    /// The completion that owns what the expansion reports, and the completions in progress
    /// around the call (`Inlining::completing`), as the call's site had them.
    pub(super) owner: crate::source::DiagOwner,
    pub(super) completing: Vec<crate::source::DiagOwner>,
    /// scalac's owner chain at the call, which a macro's `Symbol.spliceOwner` reads.
    pub(super) owners: Vec<super::site::SiteOwner>,
    pub(super) bodies_in_progress: Vec<crate::types::SymId>,
    pub(super) tree_owner: Option<super::inlining::TreeOwner>,
    /// Whether the expansion stands at the end of the call it completes (an inline given found
    /// by a search, `InlineState::site_at_end`).
    pub(super) at_end: bool,
    /// A comprehension's trailing `map` `markTrailingMap` marks (`Worker::mark_pending_for_map`), whose
    /// expansion `DropForMap.transformInlined` reads.
    for_map: Option<std::sync::Arc<super::apply::ForMapMark>>,
    /// For a call kept inside a transparent expansion, the locals of the expansions around it,
    /// innermost last, which a class its expansion makes captures (`InlineState::outer_locals`).
    pub(super) outer_locals: Vec<Vec<crate::types::SymId>>,
    /// The receiver's type as the typing gave it (`InlineState::recv_types`), which the
    /// expansion's `this` takes.
    pub(super) recv_type: Option<crate::types::TypeId>,
    /// Whether a `this` receiver's outermost cast or ascription wrote `this.type` (`InlineState::this_written`).
    pub(super) recv_this_written: Option<bool>,
}

/// A node changed in place, with its value or its recorded type as it was; or the pending call
/// at a node expanded ahead of the later phase (`expand_pending_in`), with the call to put back,
/// and, set aside, what its expansion reported for `restore`.
enum Rewrite {
    Expr(crate::tir::TExprId, crate::tir::TExpr),
    Type(crate::tir::TExprId, Option<crate::types::TypeId>),
    Consumed(crate::tir::TExprId, Option<Box<PendingCall>>, Vec<crate::source::Diagnostic>),
}

impl Attempts {
    /// How many times work done on demand began inside an attempt.
    #[inline]
    pub fn demanded(&self) -> u32 {
        self.demanded
    }

    /// How many plain inline calls wait for their expansion.
    #[inline]
    pub fn pending_len(&self) -> usize {
        self.pending.len()
    }

    /// Whether pending plain inline calls wait and no attempt is open: an item's end flushes them.
    #[inline]
    pub fn flushes_at_item_end(&self) -> bool {
        self.open == 0 && !self.pending.is_empty()
    }

    /// Whether no attempt is open.
    #[inline]
    pub fn closed(&self) -> bool {
        self.open == 0
    }

    /// The inlining phase's expansions begin: their errors are no attempt's verdict.
    pub(super) fn flushing_begin(&mut self) {
        self.flushing += 1;
    }

    pub(super) fn flushing_end(&mut self) {
        self.flushing -= 1;
    }
}

struct Open {
    seq: u32,
    /// The length of each rarely written journal at the first write inside the attempt, or
    /// `UNTAKEN`.
    at: [u32; RARE],
    /// The trail's length and the variables' count where the attempt began (`Mark`'s), what its retraction undoes
    /// down to and the variables it keeps the instances of (`retract_trail`): `Worker::permanent_instance`'s.
    trail: u32,
    vars: u32,
}

#[derive(Clone, Copy)]
struct Promoted {
    keep: Keep,
    diags: (u32, u32),
    records: (u32, u32),
    rare: [(u32, u32); RARE],
}

/// Which attempts a promoted range is not the work of.
#[derive(Clone, Copy)]
enum Keep {
    /// Work for a definition, one past the index of its symbol: not the work of an attempt
    /// that began with at least this many symbols.
    Made(u32),
    /// The typing of an argument an `ArgCache` retains: not the work of an attempt that began
    /// after the cache opened, this being the last sequence number then.
    Since(u32),
}

impl Keep {
    #[inline]
    fn by(self, m: &Mark) -> bool {
        match self {
            Keep::Made(made) => made <= m.syms,
            Keep::Since(seq) => m.seq > seq,
        }
    }
}

/// Where an attempt began in the journals it marks at once: what lies past it is the
/// attempt's.
#[derive(Clone, Copy)]
pub(super) struct Mark {
    seq: u32,
    outer: u32,
    trail: u32,
    vars: u32,
    syms: u32,
    diags: u32,
    error_nodes: u32,
    index: Recorded,
}

impl Mark {
    /// The attempt as the capture's drop asks it whether it keeps work done on demand
    /// (`Keep::by`, `crate::tir::capture::HoldKeep`).
    #[inline]
    pub(super) fn dropper(&self) -> crate::tir::capture::Dropper {
        crate::tir::capture::Dropper { syms: self.syms, seq: self.seq }
    }
}

/// What a set-aside attempt wrote, for `restore`.
pub(super) struct SetAside {
    redo: Vec<Redo>,
    diags: Vec<Diagnostic>,
    /// The positions among `diags` of the late ones.
    late: Vec<u32>,
    index: Taken,
    error_nodes: u32,
    infos: Vec<InfoMessage>,
    matches: Vec<DeferredMatch>,
    bounds: Vec<DeferredBound>,
    /// The changed nodes with what the attempt gave them.
    rewrites: Vec<Rewrite>,
    pending: Vec<PendingInline>,
}

/// The journal positions work done on demand began at (`Worker::promote_begin`).
pub(super) struct PromoteMark {
    keep: Keep,
    /// Whether its diagnostics are kept: a definition's are, a cached argument's go with the
    /// attempt that typed it, as dotty's failed state's reporter does.
    diags_kept: bool,
    diags: u32,
    records: u32,
    marks: usize,
    rare: [u32; RARE],
    /// Where the capture stood in the units the work records in (the typing unit, and the
    /// definition's file for a definition's work): what it records there is held
    /// (`Capture::held`), as the journal keeps its entries.
    capture: [Option<(crate::source::FileId, (u32, u32))>; 2],
    /// Where the type variables and the typed nodes stood when the work began: what the work made
    /// is settled at its end before its records are held (`hold_capture`).
    vars: u32,
    nodes: u32,
}

/// The typed arguments of an application that several attempts apply, dotty's `FunProtoState`
/// (`ProtoTypes` 368 to 498): each argument typed against the first attempt's formal and
/// cached unadapted while that attempt has reported no error (`cacheTypedArg`, 471), then
/// adapted by every attempt to its own formal (`typedArg`, 556), so that nothing the typing made
/// (a macro's run, an anonymous class) is made again; an argument typed where the attempt had
/// reported an error is not cached, and is an error argument where an error lies inside it
/// (`errorArgs`, `hasInnerErrors`, 450), which ends a member's retry on its qualifier
/// (`hasErrorArg`).
pub(super) struct ArgCache {
    /// The last attempt's sequence number when the cache opened.
    seq: u32,
    file: crate::source::FileId,
    /// The depth of applications (`Worker::app_depth`) the arguments are typed at: the first
    /// application under the cache claims it (`UNCLAIMED` until then), as a `FunProto` is its
    /// application's, so that an application nested in an argument types its own arguments
    /// afresh.
    ///
    /// The typings are `typedArg`'s, unadapted (ProtoTypes.scala 556): a literal typed against
    /// the formal and cached as any argument is (dotty's `typedNumber` types `1` for a `Long`
    /// formal as a `Long` literal, which a member's retry adapts as it is), and a transparent
    /// call that is the argument itself left unexpanded, its expansion each adaptation's
    /// (`expand_unadapted`). An instance's overloaded extensions are no attempts over a cache:
    /// they are resolved on the arguments typed alone (`resolve_extension_overload`).
    depth: u32,
    args: Vec<CachedArg>,
    /// The tupled dual's typing of the arguments, a prototype of its own whose one argument is
    /// their tuple (`FunProto.tupledDual`): one where the application auto-tupled them.
    dual: Dual,
    /// The attempt under way over the arguments.
    attempt: Option<Mark>,
}

/// An argument of an `ArgCache`.
#[derive(Clone, Copy)]
pub(super) struct CachedArg {
    /// The tree typed: a named argument's value, a spliced argument's sequence.
    pub(super) key: crate::ast::ExprId,
    /// The argument as written (`n = v`, `xs*`), whose tree `hasInnerErrors` judges.
    pub(super) written: crate::ast::ExprId,
    /// A named argument, whose typing is cached adapted to the formal, as `typedNamedArg` types
    /// the value (Typer.scala 1409).
    pub(super) named: bool,
    pub(super) typed: Option<(crate::tir::TExprId, crate::types::TypeId)>,
    /// Typed with an error inside it (`errorArgs`).
    pub(super) error: bool,
}

/// The tupled dual's typing in an `ArgCache`.
#[derive(Clone, Copy, PartialEq)]
pub(super) enum Dual {
    /// Not typed, or typed where the attempt had reported an error.
    None,
    Typed(crate::tir::TExprId, crate::types::TypeId),
    /// Typed with an error inside the tuple, an element's (`errorArgs`).
    Error,
}

/// Where an argument stands in the caches: cached by an earlier attempt, held by a cache that
/// has no typing of it yet (named or not), or in none.
pub(super) enum ArgSlot {
    Cached(crate::tir::TExprId, crate::types::TypeId),
    /// Held, with the argument as written and whether it is named.
    Held { named: bool, written: crate::ast::ExprId },
    None,
}

/// What `cache_arg` did with a typing.
#[derive(PartialEq)]
pub(super) enum Cache {
    /// Cached: the attempt had reported no error.
    Kept,
    /// Not cached: the attempt had reported an error, the typing's own or an earlier one's.
    Failed,
    /// No cache holds the argument.
    Not,
}

const UNCLAIMED: u32 = 0;

/// Takes the entries of `v` from `from` on out, but those at the positions `kept` (ascending),
/// which stay in their order.
fn split_except<T>(v: &mut Vec<T>, from: usize, kept: &[usize]) -> Vec<T> {
    let from = from.min(v.len());
    if kept.is_empty() {
        return v.split_off(from);
    }
    let tail = v.split_off(from);
    let mut out = Vec::with_capacity(tail.len());
    for (i, x) in tail.into_iter().enumerate() {
        if kept.binary_search(&(from + i)).is_ok() {
            v.push(x);
        } else {
            out.push(x);
        }
    }
    out
}

/// Where the position `i` of a journal stands once its entries from `from` on but those at the
/// positions `kept` are gone.
fn moved(i: u32, from: u32, kept: &[usize]) -> u32 {
    if i <= from {
        return i;
    }
    from + kept.partition_point(|&k| (k as u32) < i) as u32
}

impl<'a> Worker<'a> {
    /// Opens the cache of the arguments of a member's first plain list, `FunProto`'s for the
    /// member's application and the extensions and conversions its retry on the qualifier tries
    /// (`tryWithImplicitOnQualifier`, Applications.scala 1373): each by the tree typed, a named
    /// one's value and a spliced one's sequence.
    pub(super) fn arg_cache_open_member(&mut self, list: Option<&super::apply::ArgList>) {
        use crate::ast::{Expr, TyExpr};
        let mut args = self.cache_buffers.pop().unwrap_or_default();
        if let Some(l) = list {
            let ast = self.cur_ast();
            for a in &l.args {
                let (super::apply::ArgSrc::Ast(e) | super::apply::ArgSrc::Hoisted(e)) = *a else { continue };
                let (key, named) = match ast.expr(e) {
                    Expr::NamedArg(_, v) => (v, true),
                    Expr::Typed(inner, t) if matches!(ast.ty(t), TyExpr::Repeated(_)) => (inner, false),
                    _ => (e, false),
                };
                // An argument the deeper selection of this member typed alone, a named one's value
                // included, is cached as `typedArgs` left it (`apply::SelectionTyped`).
                let typed = self.selection_typed_of(key).flatten();
                args.push(CachedArg { key, written: e, named, typed, error: false });
            }
        }
        self.attempt_caches.push(ArgCache { seq: self.attempts.seq, file: self.env.file, depth: UNCLAIMED, args, dual: Dual::None, attempt: None });
    }

    /// The application at `depth` begins: the innermost cache, where no application claimed it,
    /// is its.
    #[inline]
    pub(super) fn arg_cache_claim(&mut self, depth: u32) {
        if let Some(c) = self.attempt_caches.last_mut() {
            if c.depth == UNCLAIMED {
                c.depth = depth;
            }
        }
    }

    /// The attempt `m` over the cached arguments begins.
    pub(super) fn arg_cache_attempt(&mut self, m: Mark) {
        if let Some(c) = self.attempt_caches.last_mut() {
            c.attempt = Some(m);
        }
    }

    /// How many argument caches are open: where the next member's cache is opened (`Worker::keep_args`).
    pub(super) fn arg_cache_depth(&self) -> u32 {
        self.attempt_caches.len() as u32
    }

    pub(super) fn arg_cache_close(&mut self) {
        if let Some(mut c) = self.attempt_caches.pop() {
            // The cache an assignment operator's second try asked for (`Worker::keep_args`).
            if self.keep_args == Some((self.attempt_caches.len() as u32, c.file)) {
                self.keep_args = None;
                self.kept_args.clear();
                self.kept_args.extend(c.args.iter().map(|a| (a.key, a.typed)));
            }
            c.args.clear();
            self.cache_buffers.push(c.args);
        }
        // What adaptations of cached typings took as typed (`Worker::retry_typed`) is over.
        if self.attempt_caches.is_empty() && !self.retry_typed.is_empty() {
            self.retry_typed.clear();
        }
    }

    /// Whether the cache `c` holds the arguments of an application at `depth`, in this file.
    #[inline]
    fn cache_holds_at(c: &ArgCache, file: crate::source::FileId, depth: u32) -> bool {
        c.file == file && c.depth == depth
    }

    /// Where the argument `e`, typed now by the application at the current depth, stands in the
    /// caches: an earlier attempt's typing of it (from the innermost cache that has one: a
    /// cache opened inside an attempt over the same arguments, the conversion's member applied
    /// under a retry, reads its enclosing one's), or the innermost cache that holds it.
    #[inline]
    pub(super) fn arg_slot(&self, e: crate::ast::ExprId) -> ArgSlot {
        if self.attempt_caches.is_empty() {
            return ArgSlot::None;
        }
        self.arg_slot_slow(e)
    }

    #[inline(never)]
    fn arg_slot_slow(&self, e: crate::ast::ExprId) -> ArgSlot {
        let (file, depth) = (self.env.file, self.app_depth);
        let mut held = None;
        for c in self.attempt_caches.iter().rev() {
            if !Self::cache_holds_at(c, file, depth) {
                continue;
            }
            let Some(a) = c.args.iter().find(|a| a.key == e) else { continue };
            if let Some((te, ty)) = a.typed {
                return ArgSlot::Cached(te, ty);
            }
            held.get_or_insert((a.named, a.written));
        }
        match held {
            Some((named, written)) => ArgSlot::Held { named, written },
            None => ArgSlot::None,
        }
    }

    /// The innermost cache holding the argument `e` at the current depth, and its place there.
    fn arg_holder(&self, e: crate::ast::ExprId) -> Option<(usize, usize)> {
        let (file, depth) = (self.env.file, self.app_depth);
        self.attempt_caches.iter().enumerate().rev().find_map(|(k, c)| {
            if !Self::cache_holds_at(c, file, depth) {
                return None;
            }
            c.args.iter().position(|a| a.key == e).map(|i| (k, i))
        })
    }

    /// The typing of the argument `e` held by a cache begins: what the typing writes is the
    /// retained argument's, not the attempt's (`promote_end`).
    #[inline]
    pub(super) fn arg_typing_begin(&self, e: crate::ast::ExprId) -> Option<PromoteMark> {
        if self.attempts.open == 0 {
            return None;
        }
        let (k, _) = self.arg_holder(e)?;
        Some(self.promote_mark(Keep::Since(self.attempt_caches[k].seq), false))
    }

    /// Caches the typing of the argument `e` where a cache holds it and the attempt under way
    /// has reported no error (`ProtoTypes` 488: whatever reported it).
    pub(super) fn cache_arg(&mut self, e: crate::ast::ExprId, typed: (crate::tir::TExprId, crate::types::TypeId)) -> Cache {
        let Some((k, i)) = self.arg_holder(e) else { return Cache::Not };
        if !self.arg_cache_clean(k) {
            return Cache::Failed;
        }
        let a = &mut self.attempt_caches[k].args[i];
        a.typed = Some(typed);
        a.error = false;
        Cache::Kept
    }

    /// Whether the attempt under way over the cache `k` has reported no error, a late one
    /// included (scalac reports it from the kept tree, which a cached typing would keep without
    /// it: a retraction drops a cached argument's diagnostics).
    fn arg_cache_clean(&self, k: usize) -> bool {
        match self.attempt_caches[k].attempt {
            Some(m) => !self.attempt_failed(&m) && !self.attempts.late.iter().any(|&i| i >= m.diags),
            None => true,
        }
    }

    /// The argument `e`, typed where the attempt had reported an error, has one inside it
    /// (`errorArgs`).
    pub(super) fn arg_cache_error(&mut self, e: crate::ast::ExprId) {
        if let Some((k, i)) = self.arg_holder(e) {
            self.attempt_caches[k].args[i].error = true;
        }
    }

    /// The tupled dual's typing in the cache of the application at the current depth, if one
    /// is its.
    pub(super) fn dual_slot(&self) -> Option<Dual> {
        let (file, depth) = (self.env.file, self.app_depth);
        self.attempt_caches.last().filter(|c| c.file == file && c.depth == depth).map(|c| c.dual)
    }

    /// The typing of the tupled dual held by `dual_slot` begins, as `arg_typing_begin`.
    pub(super) fn dual_typing_begin(&self) -> Option<PromoteMark> {
        if self.attempts.open == 0 {
            return None;
        }
        Some(self.promote_mark(Keep::Since(self.attempt_caches.last()?.seq), false))
    }

    /// Caches the tupled dual's typing `typed`, begun at the diagnostics' index `diags`, where the
    /// attempt has reported no error; an error argument where the typing reported one, inside the
    /// tuple. Whether it cached it.
    pub(super) fn cache_dual(&mut self, typed: (crate::tir::TExprId, crate::types::TypeId), diags: usize) -> bool {
        let Some(k) = self.attempt_caches.len().checked_sub(1) else { return false };
        let clean = self.arg_cache_clean(k);
        let failed = self.diags.items[diags..].iter().any(|d| !d.is_warning);
        self.attempt_caches[k].dual = match (clean, failed) {
            (true, _) => Dual::Typed(typed.0, typed.1),
            (false, true) => Dual::Error,
            (false, false) => Dual::None,
        };
        clean
    }

    /// The innermost cache, a member's under its retry: its arguments as `CachedArg`s.
    pub(super) fn member_args(&self) -> &[CachedArg] {
        self.attempt_caches.last().map_or(&[], |c| &c.args[..])
    }

    /// Caches the typing of the member's argument `e` its retry's test typed alone
    /// (`typedArgs`, ProtoTypes.scala 508, which caches into the same map).
    pub(super) fn member_arg_put(&mut self, e: crate::ast::ExprId, typed: (crate::tir::TExprId, crate::types::TypeId)) {
        if let Some(a) = self.attempt_caches.last_mut().and_then(|c| c.args.iter_mut().find(|a| a.key == e)) {
            a.typed = Some(typed);
        }
    }

    /// Forgets the typings of the member's arguments: its application typed none, dotty's
    /// `reorder` having failed (`init`, Applications.scala 661).
    pub(super) fn member_args_forget(&mut self) {
        if let Some(c) = self.attempt_caches.last_mut() {
            for a in c.args.iter_mut() {
                a.typed = None;
                a.error = false;
            }
        }
    }

    /// The tupled dual's typing of the member's arguments.
    pub(super) fn member_dual(&self) -> Dual {
        self.attempt_caches.last().map_or(Dual::None, |c| c.dual)
    }

    pub(super) fn set_member_dual(&mut self, d: Dual) {
        if let Some(c) = self.attempt_caches.last_mut() {
            c.dual = d;
        }
    }

    /// Whether the inline call of `sym` at `span` typed now is the transparent call a member's
    /// cache types as its argument (`Worker::unadapted_call`), which is left pending for its
    /// adaptation, as `typedUnadapted` leaves it (Typer.scala 3800): not inside an expansion, a
    /// retained inline body or a quote, where `defers_plain_inline` expands a call as typed.
    pub(super) fn takes_unadapted(&mut self, sym: crate::types::SymId, span: crate::source::Span) -> bool {
        if self.unadapted_call != Some((self.env.file, span)) {
            return false;
        }
        self.unadapted_call = None;
        self.syms.sym(sym).mods & crate::ast::mods::TRANSPARENT != 0
            && self.inline.depth == 0
            && self.inline.retained == 0
            && self.inline.checking == 0
            && self.quote.level == 0
            && self.quote.macro_depth == 0
            && self.syms.sym(sym).owner != crate::symbols::Owner::Local
            && self.intrinsic_of(sym).is_none()
    }

    /// The transparent call `te` a member's cache typed unadapted (`takes_unadapted`), expanded
    /// as `Typer.adapt` expands it (4819 to 4825) against `pt`, in the attempt under way: what its
    /// expansion reports is that attempt's, and a set-aside or retraction of it takes the
    /// expansion back, the call pending again for the next attempt's adaptation, which expands it
    /// again (a macro runs once per adaptation, as under scalac's retry on the qualifier). The
    /// expansion's type, where `te` is such a call.
    #[inline]
    pub(super) fn expand_unadapted(&mut self, te: crate::tir::TExprId, pt: crate::types::TypeId) -> Option<crate::types::TypeId> {
        if self.attempts.pending.is_empty() {
            return None;
        }
        self.expand_unadapted_slow(te, pt)
    }

    #[inline(never)]
    fn expand_unadapted_slow(&mut self, te: crate::tir::TExprId, pt: crate::types::TypeId) -> Option<crate::types::TypeId> {
        let p = self.attempts.pending.iter().rev().find(|p| p.node == te)?;
        let call = p.call.as_ref()?;
        if self.syms.sym(call.call.sym).mods & crate::ast::mods::TRANSPARENT == 0 {
            return None;
        }
        let typed_as = p.typed_as;
        // What the expansion copies or reads of its arguments is expanded first, as where the
        // call expands as typed (`apply_method_in_now`).
        let mut roots = call.args.clone();
        roots.extend(call.call.recv);
        roots.extend(call.call.ext_recv.map(|(r, _)| r));
        self.expand_pending_in(&roots);
        let mut call = self.consume_pending(te)?;
        call.expected = Some(pt);
        self.expand_pending(te, typed_as, call)
    }

    /// Whether a plain inline call of `sym` typed now is kept for the inlining phase
    /// (`Inlines.needsInlining`, which holds in the typer only for a transparent method or under
    /// `Mode.ForceInline`): not a transparent method's, not one typed inside an expansion
    /// or a retained inline body, the method inlined into itself (whose nested calls teq still
    /// expands as it walks; dotty's `ForceInline` positions, an `inline if`'s condition, are
    /// among them), and only under an attempt or an item, whose unit's end keeps it.
    pub(super) fn defers_plain_inline(&mut self, sym: crate::types::SymId) -> bool {
        if self.inline.depth > 0 {
            return self.defers_in_expansion(sym);
        }
        if self.inline.retained > 0
            || self.inline.checking > 0
            || self.quote.level > 0
            || self.quote.macro_depth > 0
        {
            return false;
        }
        // So does one in the body of a member whose result type is inferred from it: dotty types
        // the call by the method's result and expands it once the member's type is known
        // (`Inlines.needsInlining` after the typer), which the macro may read (macwire's
        // `lazy val api = wire[Api]` beside the others it wires).
        let inferring = self.inferring_depth != 0 && self.body_depth == self.inferring_depth;
        let open = self.attempts.open != 0 || !self.var_frames.is_empty() || inferring;
        open && self.plain_callee(sym)
    }

    /// Whether `sym` is a callee whose call the inlining phase expands, in the typer as inside a
    /// transparent expansion (`Inlines.needsInlining`, one decision for both): not a transparent
    /// method. A local inline method's call is kept whether its definition's record is checked or
    /// its check is under way (a method the check first needed calls it back: `needsInlining` asks
    /// nothing of the callee's body); what the call checks of a forward reference (scalac's E039,
    /// the typer's) is checked here, before the record is read, where such a call keeps its
    /// expansion (`Fallback::ForwardReference`). A local inline given is
    /// found by the search, as a member's is, and expanded as the member's. A deferred inline
    /// member's call is rejected where it is typed (`Typer.adapt`'s "Deferred inline ... cannot be
    /// invoked"). Of `scala.compiletime`'s methods, those scalac declares a plain `inline def`
    /// (`error`, `requireConst`, `constValueTuple`, `summonAll`) wait for the phase as any plain
    /// call; the transparent ones and those no inline method expand where they are typed.
    fn plain_callee(&mut self, sym: crate::types::SymId) -> bool {
        let (mods, owner, defined) = {
            let info = self.syms.sym(sym);
            (info.mods, info.owner, info.def.is_some())
        };
        mods & crate::ast::mods::TRANSPARENT == 0
            && self.intrinsic_of(sym).map_or(true, |i| i.is_plain_inline())
            && !(defined && self.is_abstract_member(sym))
            && (owner != crate::symbols::Owner::Local
                || mods & crate::ast::mods::GIVEN != 0
                || matches!(self.substitution_entry(sym), Ok(_) | Err(super::substitution::Fallback::InProgress)))
    }

    /// Whether a plain inline call of `sym` met in an expansion under way stays a call kept for the
    /// inlining phase: in the typer (the phase expands what it meets), inside transparent
    /// expansions alone and none of their `Mode.ForceInline` positions (`InlineState::forcing`),
    /// as dotty's `InlineTyper` keeps it (`Inlines.needsInlining` in the typer is
    /// `needsTransparentInlining`); not where teq expands ahead of the phase (a flush, the
    /// expansion of an argument a transparent call reads), nor in a quote or a macro's run.
    pub(super) fn defers_in_expansion(&mut self, sym: crate::types::SymId) -> bool {
        if self.inlining.running
            || self.attempts.flushing > 0
            || self.inline.forcing > 0
            || self.inline.retained > 0
            || self.inline.checking > 0
            || self.quote.level > 0
            || self.quote.macro_depth > 0
        {
            return false;
        }
        let transparent = |s: crate::types::SymId| self.syms.sym(s).mods & crate::ast::mods::TRANSPARENT != 0;
        if self.inline.sites.is_empty() || !self.inline.sites.iter().all(|s| transparent(s.callee)) {
            return false;
        }
        self.plain_callee(sym)
    }

    /// Whether an error an inline intrinsic reports now is one scalac reports only in its
    /// `Inlining` phase: inside the expansion of a transparent method at typing time, under an
    /// attempt.
    pub(super) fn reports_late(&self) -> bool {
        self.attempts.open != 0
            && self.attempts.flushing == 0
            && self.inline.sites.iter().any(|s| self.syms.sym(s.callee).mods & crate::ast::mods::TRANSPARENT != 0)
    }

    /// The diagnostic just reported is late (`reports_late`).
    pub(super) fn note_late(&mut self) {
        if let Some(i) = self.diags.items.len().checked_sub(1) {
            self.attempts.late.push(i as u32);
        }
    }

    /// The first error from `from` on that is no late one.
    pub(super) fn first_error_since(&self, from: usize) -> Option<&crate::source::Diagnostic> {
        self.diags.items.iter().enumerate().skip(from).find(|(i, d)| !d.is_warning && !self.attempts.late.contains(&(*i as u32))).map(|(_, d)| d)
    }

    /// What the expansion of the pending call at `node` reported ahead of the later phase, dropped:
    /// a candidate given up for it, whose expansion is no part of the program.
    pub(super) fn drop_held(&mut self, node: crate::tir::TExprId) {
        if let Some(p) = self.attempts.pending.iter_mut().rev().find(|p| p.node == node) {
            p.held.clear();
        }
    }

    /// The diagnostics from `from` on dropped with the late marks among them: a candidate given up.
    pub(super) fn drop_reported_since(&mut self, from: usize) {
        self.diags_cut_at(from);
        self.diags.items.truncate(from);
    }

    /// The diagnostics from `from` on about to leave the list (dropped, or held for a flush): the
    /// late marks among them go, and no promoted range keeps a position past `from`, which the
    /// next diagnostic would take.
    pub(super) fn diags_cut_at(&mut self, from: usize) {
        if !self.attempts.late.is_empty() {
            self.attempts.late.retain(|&i| (i as usize) < from);
        }
        let from = from as u32;
        for p in self.attempts.promoted.iter_mut() {
            p.diags = (p.diags.0.min(from), p.diags.1.min(from));
        }
    }

    /// `f` typed as a unit of its own, a body typed on demand: not in the flush or the given's
    /// arguments that demanded it, so that its early expansions keep their order and hold
    /// what they report as at the walk.
    pub(super) fn as_own_unit<T>(&mut self, f: impl FnOnce(&mut Self) -> T) -> T {
        let flushing = std::mem::replace(&mut self.attempts.flushing, 0);
        let given_args = std::mem::replace(&mut self.attempts.given_args, 0);
        let result = f(self);
        self.attempts.flushing = flushing;
        self.attempts.given_args = given_args;
        result
    }

    /// Registers the call `node`, typed as a call, for its expansion in the later phase.
    #[allow(clippy::too_many_arguments)]
    pub(super) fn defer_plain_inline(
        &mut self,
        node: crate::tir::TExprId,
        call: &super::apply::MethodCall,
        sig: &std::sync::Arc<crate::symbols::MethodSig>,
        subst: &crate::types::Subst,
        args: &[crate::tir::TExprId],
        arg_types: Vec<(crate::tir::TExprId, crate::types::TypeId)>,
        ret_ty: crate::types::TypeId,
        typed_as: crate::types::TypeId,
        span: crate::source::Span,
        expected: Option<crate::types::TypeId>,
    ) {
        // The types as they are solved now: a later rollback of a probe that forced this typing
        // may reopen a variable they name.
        let owner_subst = call.owner_subst.iter().map(|&(p, t)| (p, self.zonk(t))).collect();
        let call_sym = call.sym;
        let call = super::apply::MethodCall { recv: call.recv, sym: call.sym, owner_subst, ext_recv: call.ext_recv, prefix: call.prefix, refined: call.refined.clone() };
        let subst = subst.iter().map(|&(p, t)| (p, self.zonk(t))).collect();
        let arg_types = arg_types.into_iter().map(|(e, t)| (e, self.zonk(t))).collect();
        let ret_ty = self.zonk(ret_ty);
        let expected = expected.map(|t| self.zonk(t));
        // A call met in a transparent expansion stands where the outermost call does, in the
        // scopes the expanded bodies open around it (`defers_in_expansion`): what its expansion
        // searches at the site, and where it reports, as its `Inlined` stands in dotty's tree.
        let (env, span, mut outer_locals) = match (self.inline.depth > 0, self.inline.site_env.clone(), self.inline.sites.first().map(|s| s.span)) {
            (true, Some(site), Some(at)) => {
                let mut locals = self.inline.outer_locals.clone();
                locals.push(self.env_locals());
                let env = self.expansion_site_env(&site).0;
                (self.shared_site_env(env), at, locals)
            }
            _ => (self.shared_worker_env(), span, Vec::new()),
        };
        // The lazy locals of the givens open around the call (`open_knots`), which a class its expansion makes captures.
        let knots = self.open_knots();
        if !knots.is_empty() {
            outer_locals.push(knots);
        }
        let recv_type = call.recv.and_then(|r| self.inline.recv_types.remove(&r)).map(|t| self.zonk(t));
        let recv_this_written = call.recv.and_then(|r| self.inline.this_written.get(&r).copied());
        let pending = PendingCall {
            call,
            sig: sig.clone(),
            subst,
            args: args.to_vec(),
            arg_types,
            ret_ty,
            span,
            expected,
            env,
            gadt: self.gadt.clone(),
            body_node: self.body_node,
            of_bodies: self.diags.of_bodies,
            owner: self.diags.owner,
            completing: self.inlining.completing.clone(),
            owners: self.sites.owners.clone(),
            bodies_in_progress: self.bodies_in_progress.clone(),
            tree_owner: self.inlining.tree_owner,
            at_end: self.inline.site_at_end,
            for_map: None,
            outer_locals,
            recv_type,
            recv_this_written,
        };
        let len = self.attempts.pending.len();
        self.note_rare(Rare::Pending, len);
        let place = self.walk_place();
        self.prog.mark_kept(node);
        self.attempts.pending.push(PendingInline { node, typed_as, call: Some(pending), seq: self.attempts.seq, held: Vec::new(), place });
        // The dialect's refusal is the call's, where the program writes it (teq's own, no phase
        // of scalac's).
        if self.inline.depth == 0 {
            self.restrict_inline_call(call_sym, span);
        }
        // The call's dependency on the callee's body is recorded where the phase expands it, or,
        // in a build that reported an error and runs no phase, where the phase gives way
        // (`Worker::inlining_phase`).
    }


    /// The pending entries from `start` on, taken out of the journal.
    pub(super) fn take_pending_from(&mut self, start: usize) -> Vec<PendingInline> {
        if self.attempts.pending.len() <= start {
            return Vec::new();
        }
        let taken = self.attempts.pending.split_off(start);
        self.pending_cut_at(start);
        taken
    }

    /// The pending entries from `start` on that the typing of the file `file` registered, taken out
    /// of the journal; those another file's typing registered stay, in their order (a round of
    /// the inlining phase given up takes back its own file's calls alone, `Worker::roll_back`).
    pub(super) fn drop_pending_of(&mut self, start: usize, file: u32) {
        debug_assert!(self.attempts.open == 0, "a round given up inside an attempt");
        let since = self.take_pending_from(start);
        self.attempts.pending.extend(since.into_iter().filter(|p| p.place.file != file));
    }

    /// The end of a unit the parallel typer publishes once it is made (a member's body, a class's
    /// `TClass`), which the interpreter may also run at once: the calls it registered from `start`
    /// on expanded first, since a published record is not changed before the merge, at one
    /// worker as at several.
    pub(super) fn flush_pending_since(&mut self, start: usize) {
        if self.attempts.pending.len() > start {
            self.flush_pending_from(start);
        } else if !self.inline_unboxes.is_empty() && self.attempts.open == 0 {
            self.apply_inline_unboxes();
        }
    }

    /// The end of a unit the parallel typer publishes once it is made (an item, a member's body, a
    /// class's `TClass`), whose file is `file`: its plain inline calls from `start` on are kept for
    /// the inlining phase, as dotty's typer leaves a call in the tree for its `Inlining`
    /// (`Inlines.needsInlining`), each with its site's context; a library's or the std's body,
    /// compiled code whose own compilation inlined it, has them expanded now, which is the form the
    /// interpreter runs.
    ///
    /// A class of a block (a local or anonymous class, a SAM's), lifted with what it captures,
    /// keeps its calls too: the captures teq reads off the class's typed nodes where its typing
    /// ends are completed after the phase (`settle_lifted_captures`), as dotty's `LambdaLift`
    /// runs after its `Inlining` over the expanded trees.
    #[inline]
    pub(super) fn end_unit(&mut self, start: usize, file: crate::source::FileId) {
        if self.attempts.pending.len() <= start
            && self.attempts.fold_later.is_empty()
            && self.attempts.index_later.is_empty()
            && self.inline_unboxes.is_empty()
        {
            return;
        }
        self.end_unit_now(start, file);
    }

    #[inline(never)]
    fn end_unit_now(&mut self, start: usize, file: crate::source::FileId) {
        if !self.program_file(file) {
            return self.flush_pending_since(start);
        }
        for p in self.take_pending_from(start) {
            self.keep_for_phase(p);
        }
        self.keep_folds_for_phase();
        if !self.inline_unboxes.is_empty() && self.attempts.open == 0 {
            self.apply_inline_unboxes();
        }
    }

    /// The `if`s and tuple indexes whose folding waits for pending calls, folded once the phase
    /// expanded them (`fold_conditions_later`, `fold_indexes_later`).
    pub(super) fn keep_folds_for_phase(&mut self) {
        if !self.attempts.fold_later.is_empty() {
            let later = std::mem::take(&mut self.attempts.fold_later);
            self.inlining.fold_later.extend(later);
        }
        if !self.attempts.index_later.is_empty() {
            let later = std::mem::take(&mut self.attempts.index_later);
            self.inlining.index_later.extend(later);
        }
    }

    /// The `if`s and tuple indexes the phase's expansions may fold, folded.
    pub(super) fn fold_kept_folds(&mut self) {
        self.attempts.fold_later = std::mem::take(&mut self.inlining.fold_later);
        self.attempts.index_later = std::mem::take(&mut self.inlining.index_later);
        self.fold_conditions_later();
        self.fold_indexes_later();
        self.keep_folds_for_phase();
    }

    /// The pending calls registered from position `start` on, expanded.
    pub(super) fn flush_pending_from(&mut self, start: usize) {
        self.release_held(start);
        self.attempts.flushing += 1;
        self.flush_pending_now(start);
        self.attempts.flushing -= 1;
        self.fold_conditions_later();
        self.fold_indexes_later();
        if !self.inline_unboxes.is_empty() && self.attempts.open == 0 {
            self.apply_inline_unboxes();
        }
    }

    fn flush_pending_now(&mut self, start: usize) {
        while self.attempts.pending.len() > start {
            let pending = self.attempts.pending.split_off(start);
            self.pending_cut_at(start);
            for p in pending {
                if let Some(call) = p.call {
                    self.expand_pending(p.node, p.typed_as, call);
                }
            }
        }
    }

    /// The entries of the pending journal from `start` on taken by a unit's flush under an open
    /// attempt: the positions in it that the open attempts and the promoted ranges hold past
    /// `start` come back to it, so that what is registered next is the innermost attempt's and no
    /// range keeps an entry that took a flushed one's place.
    fn pending_cut_at(&mut self, start: usize) {
        let start = start as u32;
        for open in self.attempts.stack.iter_mut() {
            let at = &mut open.at[Rare::Pending as usize];
            if *at != UNTAKEN && *at > start {
                *at = start;
            }
        }
        for p in self.attempts.promoted.iter_mut() {
            let (a, b) = &mut p.rare[Rare::Pending as usize];
            *a = (*a).min(start);
            *b = (*b).min(start);
        }
    }

    /// The pending calls inside the trees of `roots`, the arguments of an expansion run now (a
    /// transparent call's, an intrinsic's such as `requireConst`, a searched inline given's, a
    /// constant narrowing's), expanded first in the order they were typed, after the pending
    /// calls typed before them: the expansion copies an inline parameter's argument and reads its
    /// constant. dotty leaves them inside the copies for its `Inlining`
    /// phase; teq expands each once, before, as it did where every call expanded as typed. What
    /// the expansion reports is held for the flush of the call's unit, where the later phase
    /// reports it (`PendingInline::held`), so that it fails no attempt, as scalac reports it after
    /// typing; in a flush, it is reported in place, late under an attempt. The first error the
    /// expansion of a call in `roots` reported while typing.
    pub(super) fn expand_pending_in(&mut self, roots: &[crate::tir::TExprId]) -> Option<String> {
        self.expand_pending_in_keeping(roots, false)
    }

    /// `expand_pending_in` for a call about to be bound to a temporary (`expand_before_binding`),
    /// whose expansion decides the binding once: where the call was typed before the innermost
    /// open attempt, its expansion and what it reports are that typing's and stay when the
    /// attempt is retracted, as those of the calls typed before it do, so that an overload's
    /// alternative given up leaves it expanded for the next, which neither expands it again nor
    /// loses its error.
    pub(super) fn expand_pending_kept(&mut self, roots: &[crate::tir::TExprId]) {
        self.expand_pending_in_keeping(roots, true);
    }

    fn expand_pending_in_keeping(&mut self, roots: &[crate::tir::TExprId], keep_roots: bool) -> Option<String> {
        let mut live: Vec<crate::tir::TExprId> = self.attempts.pending.iter().filter(|p| p.call.is_some()).map(|p| p.node).collect();
        if live.is_empty() {
            return None;
        }
        live.sort_unstable();
        let mut found: Vec<crate::tir::TExprId> = Vec::new();
        'walk: for &r in roots {
            for e in self.prog.descendants(r) {
                if live.binary_search(&e).is_ok() && !found.contains(&e) {
                    found.push(e);
                    if found.len() == live.len() {
                        break 'walk;
                    }
                }
            }
        }
        if found.is_empty() {
            return None;
        }
        // The calls typed before them that still wait are expanded first, in their order, so that
        // the expansions keep the order the calls were typed in, dotty's within a body (a macro
        // sharing state sees it). Such an expansion is its call's typing's: an attempt begun
        // after the call was typed keeps it when retracted (`Keep::Since`), as it keeps work done
        // on demand. Not in a flush, which expands its unit's calls in their order.
        let mut failed = None;
        let last = if self.attempts.flushing == 0 { self.attempts.pending.iter().rposition(|p| p.call.is_some() && found.contains(&p.node)) } else { None };
        for i in 0..self.attempts.pending.len() {
            let Some(p) = self.attempts.pending.get_mut(i) else { break };
            if p.call.is_none() {
                continue;
            }
            let before = last.is_some_and(|l| i < l) && !found.contains(&p.node);
            if !before && !found.contains(&p.node) {
                continue;
            }
            let (node, typed_as, seq) = (p.node, p.typed_as, p.seq);
            let promote = ((before || keep_roots) && self.attempts.open > seq).then(|| self.promote_mark(Keep::Since(seq), true));
            let Some(call) = self.consume_pending(node) else { continue };
            let diags = self.diags.items.len();
            let typing = self.attempts.flushing == 0;
            self.attempts.flushing += 1;
            self.expand_pending(node, typed_as, call);
            self.attempts.flushing -= 1;
            if typing {
                // What it reports waits for the flush of the call's unit (`PendingInline::held`).
                if self.diags.items.len() > diags {
                    self.diags_cut_at(diags);
                    let mut held = self.diags.items.split_off(diags);
                    for d in &mut held {
                        d.position.ahead_of_phase();
                    }
                    if failed.is_none() && !before {
                        failed = held.iter().find(|d| !d.is_warning).map(|d| d.msg.clone());
                    }
                    if let Some(p) = self.attempts.pending.iter_mut().rev().find(|p| p.node == node) {
                        p.held = held;
                    }
                }
            } else if self.attempts.open != 0 {
                for j in diags..self.diags.items.len() {
                    if !self.diags.items[j].is_warning {
                        self.attempts.late.push(j as u32);
                    }
                }
            }
            self.promote_end(promote);
        }
        // An index they leave a constant is dropped before the expansion copies it.
        self.fold_indexes_later();
        failed
    }

    /// The calls still pending inside the trees of `roots`, trees no kept tree holds, go unexpanded.
    pub(super) fn drop_pending_in(&mut self, roots: &[crate::tir::TExprId]) {
        let mut inside: Vec<crate::tir::TExprId> = Vec::new();
        for &r in roots {
            inside.extend(self.prog.descendants(r));
        }
        inside.sort_unstable();
        for p in self.attempts.pending.iter_mut() {
            if p.call.is_some() && inside.binary_search(&p.node).is_ok() {
                p.call = None;
            }
        }
    }

    /// The calls still pending in the trees of `roots`, where each is one a copy carries whole
    /// (`copyable_pending`); `None` where another is among them, which `expand_pending_in` expands
    /// before the expansion copies it.
    pub(super) fn copyable_pending_in(&self, roots: &[crate::tir::TExprId]) -> Option<Vec<crate::tir::TExprId>> {
        let mut found = Vec::new();
        for &r in roots {
            for e in self.prog.descendants(r) {
                let Some(p) = self.attempts.pending.iter().rev().find(|p| p.node == e && p.call.is_some()) else { continue };
                if !self.copyable_pending(e, p.call.as_ref().unwrap()) {
                    return None;
                }
                found.push(e);
            }
        }
        Some(found)
    }

    /// Whether the pending call `e` is one a copy of its node carries with the state its expansion
    /// reads: a static or a method call whose node lists the call's arguments and whose receiver
    /// is the call's, no extension's receiver apart, its arguments' recorded types of those nodes.
    fn copyable_pending(&self, e: crate::tir::TExprId, call: &PendingCall) -> bool {
        use crate::tir::TExpr;
        if call.call.ext_recv.is_some() {
            return false;
        }
        let (recv, list) = match self.prog.expr(e) {
            TExpr::CallStatic(_, l) => (None, l),
            TExpr::CallMethod(r, _, l) => (Some(r), l),
            _ => return false,
        };
        let items = self.prog.expr_list(list);
        items == call.args.as_slice()
            && (call.call.recv.is_none() || call.call.recv == recv)
            && call.arg_types.iter().all(|&(a, _)| items.contains(&a) || Some(a) == call.call.recv)
    }

    /// The copy `copy` of the pending call `orig`, pending in its turn with the receiver and the
    /// arguments the copy has: a transparent expansion keeps a plain call among its arguments in
    /// each copy of the inline parameter, each expanded by the later phase where it survives, as
    /// dotty's `Inlining.InliningTreeMap.transform` expands each surviving call with its own
    /// children.
    pub(super) fn pend_copy(&mut self, orig: crate::tir::TExprId, copy: crate::tir::TExprId) {
        use crate::tir::TExpr;
        let Some(p) = self.attempts.pending.iter().rev().find(|p| p.node == orig && p.call.is_some()) else { return };
        let (typed_as, mut call) = (p.typed_as, p.call.clone().unwrap());
        if !self.copyable_pending(orig, &call) {
            return;
        }
        let (copy_recv, copy_list) = match self.prog.expr(copy) {
            TExpr::CallStatic(_, l) => (None, l),
            TExpr::CallMethod(r, _, l) => (Some(r), l),
            _ => return,
        };
        let copied: Vec<crate::tir::TExprId> = self.prog.expr_list(copy_list).to_vec();
        if copied.len() != call.args.len() {
            return;
        }
        let renamed = |e: crate::tir::TExprId| -> crate::tir::TExprId {
            match call.args.iter().position(|&a| a == e) {
                Some(i) => copied[i],
                None if Some(e) == call.call.recv => copy_recv.unwrap_or(e),
                None => e,
            }
        };
        call.arg_types = call.arg_types.iter().map(|&(a, t)| (renamed(a), t)).collect();
        if call.call.recv.is_some() {
            call.call.recv = copy_recv;
        }
        call.args = copied;
        let len = self.attempts.pending.len();
        self.note_rare(Rare::Pending, len);
        let place = self.walk_place();
        self.prog.mark_kept(copy);
        self.attempts.pending.push(PendingInline { node: copy, typed_as, call: Some(call), seq: self.attempts.seq, held: Vec::new(), place });
    }

    /// The pending calls among `originals` that the expansion `expanded` does not hold: copies of
    /// them stand in its tree (`pend_copy`), so that they are dropped unexpanded, as an inline
    /// parameter's argument is in scalac's expansion.
    pub(super) fn drop_pending_copied(&mut self, originals: &[crate::tir::TExprId], expanded: crate::tir::TExprId) {
        let kept: Vec<crate::tir::TExprId> = self.prog.descendants(expanded).filter(|e| originals.contains(e)).collect();
        for &o in originals {
            if !kept.contains(&o) {
                self.consume_pending(o);
            }
        }
    }

    /// Whether `te` is a call still pending, its unit's or one a unit kept for the inlining phase.
    pub(super) fn is_pending_call(&self, te: crate::tir::TExprId) -> bool {
        self.inlining.holds(te) || !self.attempts.pending.is_empty() && self.attempts.pending.iter().rev().any(|p| p.node == te && p.call.is_some())
    }

    /// The pending inline call `te` is a comprehension's trailing `map` (`Desugar.makeFor`'s `TrailingForMap` on
    /// the call dotty's `Inlined` node keeps), over the receiver `recv` of type `recv_ty`.
    pub(super) fn mark_pending_for_map(&mut self, te: crate::tir::TExprId, recv: crate::tir::TExprId, recv_ty: crate::types::TypeId, watch: Box<super::apply::ForMapWatch>) {
        if let Some(call) = self.attempts.pending.iter_mut().rev().find(|p| p.node == te).and_then(|p| p.call.as_mut()) {
            call.for_map = Some(std::sync::Arc::new(super::apply::ForMapMark { recv, recv_ty, watch }));
        }
    }

    /// The type the typing gave `te`, a call still pending.
    pub(super) fn pending_type(&self, te: crate::tir::TExprId) -> Option<crate::types::TypeId> {
        if let Some(t) = self.inlining.typed_as(te) {
            return Some(t);
        }
        if self.attempts.pending.is_empty() {
            return None;
        }
        self.attempts.pending.iter().rev().find(|p| p.node == te && p.call.is_some()).map(|p| p.typed_as)
    }

    /// Whether the tree of `te` holds a call still pending.
    pub(super) fn holds_pending_call(&self, te: crate::tir::TExprId) -> bool {
        if self.inlining.index.is_empty() && self.attempts.pending.iter().all(|p| p.call.is_none()) {
            return false;
        }
        self.prog.descendants(te).any(|e| self.is_pending_call(e))
    }

    /// The `if`s whose conditions held pending calls (`mark_taken_branch`), folded once their
    /// calls are expanded: the branch a constant condition takes marked for the concatenation.
    fn fold_conditions_later(&mut self) {
        if self.attempts.fold_later.is_empty() {
            return;
        }
        let later = std::mem::take(&mut self.attempts.fold_later);
        for (cond, te) in later {
            if self.holds_pending_call(cond) {
                self.attempts.fold_later.push((cond, te));
            } else if let Some(first) = self.folded_condition(cond) {
                self.prog.mark_taken(te, first);
            }
        }
    }

    /// What the expansions ahead of the later phase of the calls registered from `start` on
    /// reported while typing (`PendingInline::held`), reported at their unit's flush, late under
    /// an attempt open.
    fn release_held(&mut self, start: usize) {
        for i in start..self.attempts.pending.len() {
            if self.attempts.pending[i].held.is_empty() || self.attempts.pending[i].call.is_some() {
                continue;
            }
            for d in std::mem::take(&mut self.attempts.pending[i].held) {
                if self.attempts.open != 0 && !d.is_warning {
                    self.attempts.late.push(self.diags.items.len() as u32);
                }
                self.diags.push(d);
            }
        }
    }

    /// The tuple indexes over pending calls (`index_later`) whose calls are expanded: one the
    /// expansions leave a constant is dropped, the block left the element's read, as an index
    /// typed a constant is; one they leave an effect to is evaluated before the read.
    fn fold_indexes_later(&mut self) {
        if self.attempts.index_later.is_empty() {
            return;
        }
        let later = std::mem::take(&mut self.attempts.index_later);
        for (index, te, elem) in later {
            if self.holds_pending_call(index) {
                self.attempts.index_later.push((index, te, elem));
            } else if self.fold_constant_as_typed(index).is_some() {
                let value = self.prog.expr(elem);
                self.journal_typed(te);
                self.rewrite_expr(te, value);
            }
        }
    }

    /// Takes the pending call at `node` out of the queue for its expansion ahead of the later
    /// phase, journaled while an attempt is open: a retraction puts the call back and the node's
    /// value with it (a cached argument's call, which the next attempt finds pending again).
    fn consume_pending(&mut self, node: crate::tir::TExprId) -> Option<PendingCall> {
        let call = self.attempts.pending.iter_mut().rev().find(|p| p.node == node)?.call.take()?;
        if self.attempts.open != 0 {
            let len = self.attempts.rewrites.len();
            self.note_rare(Rare::Rewrites, len);
            self.attempts.rewrites.push(Rewrite::Consumed(node, Some(Box::new(call.clone())), Vec::new()));
        }
        Some(call)
    }

    /// The pending call at `node` expanded, with what it captured of its site restored, the node
    /// replaced in place by the expansion.
    pub(super) fn expand_pending(&mut self, node: crate::tir::TExprId, typed_as: crate::types::TypeId, p: PendingCall) -> Option<crate::types::TypeId> {
        let gadt = std::mem::replace(&mut self.gadt, p.gadt);
        let body_node = std::mem::replace(&mut self.body_node, p.body_node);
        let of_bodies = std::mem::replace(&mut self.diags.of_bodies, p.of_bodies);
        let owner = std::mem::replace(&mut self.diags.owner, p.owner);
        let completing = std::mem::replace(&mut self.inlining.completing, p.completing);
        let owners = std::mem::replace(&mut self.sites.owners, p.owners);
        let bodies = std::mem::replace(&mut self.bodies_in_progress, p.bodies_in_progress);
        let arg_types: Vec<_> = p.arg_types.into_iter().map(|(e, t)| (e, self.zonk(t))).collect();
        let arg_types = std::mem::replace(&mut self.inline.arg_types, arg_types);
        let (mut call, sig, args, span, for_map) = (p.call, p.sig, p.args, p.span, p.for_map);
        call.owner_subst = call.owner_subst.iter().map(|&(q, t)| (q, self.zonk(t))).collect();
        let subst: crate::types::Subst = p.subst.iter().map(|&(q, t)| (q, self.zonk(t))).collect();
        let ret_ty = self.zonk(p.ret_ty);
        let expected = p.expected.map(|t| self.zonk(t));
        // The phase's walk keeps a block's scope record in place across its calls
        // (`Inlining::installed`); any other expansion takes the call's environment around it.
        let installed = self.inline.depth == 0 && self.inlining.installed.as_ref().is_some_and(|i| std::sync::Arc::ptr_eq(i, &p.env));
        let env = if installed { None } else { Some(std::sync::Arc::try_unwrap(p.env).unwrap_or_else(|shared| (*shared).clone())) };
        let at_end = std::mem::replace(&mut self.inline.site_at_end, p.at_end);
        let outer_locals = std::mem::replace(&mut self.inline.outer_locals, p.outer_locals);
        if let (Some(r), Some(t)) = (call.recv, p.recv_type) {
            let t = self.zonk(t);
            self.inline.recv_types.insert(r, t);
        }
        if let (Some(r), Some(w)) = (call.recv, p.recv_this_written) {
            self.inline.this_written.insert(r, w);
        }
        let expanded = self.with_tree_owner(p.tree_owner, |t| match env {
            Some(env) => t.with_env(env, |t| t.expand_inline(&call, &sig, &subst, &args, ret_ty, span, expected)),
            None => t.expand_inline(&call, &sig, &subst, &args, ret_ty, span, expected),
        });
        self.inline.outer_locals = outer_locals;
        self.inline.site_at_end = at_end;
        self.inline.arg_types = arg_types;
        self.gadt = gadt;
        self.body_node = body_node;
        self.diags.of_bodies = of_bodies;
        self.diags.owner = owner;
        self.inlining.completing = completing;
        self.sites.owners = owners;
        self.bodies_in_progress = bodies;
        if flush_trace() {
            let name = self.name_str(self.syms.sym(call.sym).name);
            eprintln!("flush {} at {:?}: {:?}", name, span, expanded.map(|(e, _)| self.prog.expr(e)));
        }
        // An expansion the inlining phase's first round gave up leaves the call as it was
        // (`Worker::expand_suspending`), and so does one made in the phase while a run is
        // suspended (`Inlining::run_suspended`): a unit flushed inside the run that stops, its
        // nested macro's result standing for nothing. The run's owner gives its file's round up
        // where it ends (`hit_suspension`); at typing time no round is recorded, and the result
        // is installed.
        if self.inlining.suspended_hit || (self.inlining.run_suspended && self.inlining.running) {
            return None;
        }
        let (expanded, ty) = expanded?;
        // `DropForMap.transformInlined` of a trailing `map`'s expansion, its call kept as dotty's `Inlined` keeps it.
        let (expanded, ty) = match &for_map {
            Some(mark) => {
                let inlined = super::apply::ForMapInlined { expansion: expanded, recv: call.recv, sym: call.sym, args: args.clone() };
                self.transform_inlined_map(expanded, ty, &inlined, mark.recv, mark.recv_ty, &mark.watch).unwrap_or((expanded, ty))
            }
            None => (expanded, ty),
        };
        {
            if expanded != node {
                // The call stays what reflection reads of the typed tree (`Inlining::journal`).
                if self.prog.is_kept(node) {
                    self.journal_typed(node);
                }
                // A type the typing gave the call's node after it was typed (an `Int` widened to
                // `Double` in place, `widen_numeric`) stays, as it stays on an expansion's node.
                // A numeric widening is the node retyped (an `Int` node typed `Double`); another
                // type the typing gave it (an ascription to `Any`, which boxes the value as its own
                // class) stands over the expansion, which keeps its own, as over a narrowed literal.
                let changed = match self.prog.type_of(node) {
                    Some(t) if t != typed_as && self.zonk(t) != self.zonk(typed_as) => Some(t),
                    _ => None,
                };
                match changed {
                    Some(t) if self.is_numeric(t).is_none() || self.is_numeric(ty).is_none() => {
                        self.rewrite_expr(node, crate::tir::TExpr::Block(crate::ast::ListRef::EMPTY, expanded));
                        self.retype_expr(node, t);
                    }
                    _ => {
                        let value = self.prog.expr(expanded);
                        self.rewrite_expr(node, value);
                        self.retype_expr(node, changed.unwrap_or(ty));
                        self.move_expansion_marks(expanded, node);
                    }
                }
                self.prog.copy_chain_marks(expanded, node);
                self.move_declared(expanded, node);
                if self.capturing() {
                    self.capture_moved(expanded, node);
                }
                // What was noted of the expansion's root (`inline_unboxes`) is of the call's node,
                // where its value stands now.
                if changed.is_none() {
                    for entry in self.inline_unboxes.iter_mut().filter(|e| e.0 == expanded) {
                        entry.0 = node;
                    }
                }
            }
        }
        Some(self.prog.type_of(node).unwrap_or(ty))
    }

    /// What the expansion's root `from` is recorded as, given to the call's node `to` that takes its
    /// value, as `copy_expr` gives a copy: the expansion's record (by which the JavaScript emitter
    /// shares one function among the expansions of one shape, docs/TARGETS.md), its leaf, widening
    /// and opacity marks, its `this` note, its evaluation and the language server's record of it.
    fn move_expansion_marks(&mut self, from: crate::tir::TExprId, to: crate::tir::TExprId) {
        // What the root names it names from the call's node now, which a call ahead named its callee from.
        if !self.prog.forward.places.is_empty() {
            self.forward_move(from, to);
        }
        if !self.prog.forward.accessors.is_empty() {
            self.accessor_move(from, to);
        }
        // An `erasedValue` the expansion is stands in the call's node now.
        for made in self.erased_values.iter_mut().filter(|m| m.0 == from) {
            made.0 = to;
        }
        if self.prog.is_expansion(from) {
            match self.prog.expansions.get(&from) {
                Some(&x) => self.prog.note_expansion(to, x),
                None => self.prog.mark_expansion(to),
            }
        }
        if self.prog.is_leaf(from) {
            self.prog.note_leaf(to);
        }
        if self.prog.is_widened(from) {
            self.prog.mark_widened(to);
        }
        if self.prog.is_ascribed(from) {
            self.prog.mark_ascribed(to);
        }
        if self.prog.is_inlined_null(from) {
            self.prog.mark_inlined_null(to);
        }
        if self.prog.is_opaque(from) {
            self.prog.mark_opaque(to);
        }
        // An identifier of an own parameter accessor the expansion is stays one (`into_constr`), as an empty anonymous
        // class's creation does (`MARK_ANON_PARENT`).
        if self.expr_marks.get(&from).is_some_and(|&m| m & super::MARK_PARAM_IDENT != 0) {
            self.mark_param_ident(to);
        }
        if self.inline.evaluated.contains_key(&from) {
            self.inline.evaluated.insert(to, ());
        }
        // A `this` the expansion is keeps what its method's result type wrote (`note_wrapped_result`), which a call
        // on it reads, unless the call's node has a note of its own: an enclosing definition's result type, the
        // outermost, stands.
        if !self.inline.this_written.contains_key(&to) {
            self.move_written_this(from, to);
        }
        if let Some(ix) = self.index.as_mut() {
            if let Some(&sym) = ix.expansions.get(&from) {
                ix.expansions.insert(to, sym);
            }
            if ix.conversions.contains_key(&from) {
                ix.conversions.insert(to, ());
            }
            if let Some(&sym) = ix.selected.get(&from) {
                ix.selected.insert(to, sym);
            }
        }
    }

    /// The diagnostics from `from` on dropped as a retraction drops them, the late ones' positions
    /// among them with them (what a file's round the inlining phase gives up reported after its
    /// suspension, `Worker::keep_suspension_prefix`).
    pub(super) fn drop_diagnostics_from(&mut self, from: usize) {
        if !self.attempts.late.is_empty() {
            self.attempts.late.retain(|&i| (i as usize) < from);
        }
        if self.diags.items.len() > from {
            self.drop_diagnostics(from);
        }
    }

    /// Drops the diagnostics from `from` on: through `discard_diagnostics` where one counted in
    /// the loader's census of unsupported bodies, by a truncation otherwise.
    fn drop_diagnostics(&mut self, from: usize) {
        if self.loaded.is_some() && self.diags.items[from..].iter().any(|d| d.msg.starts_with("not supported yet: ")) {
            self.discard_counted(from);
        } else {
            self.diags.items.truncate(from);
        }
    }

    /// The lowest trail position from which an open attempt's retraction (or setting aside) undoes the instance of `v`:
    /// the outermost attempt begun after `v` was made, whose retraction keeps no instance of an older variable
    /// (`retract_trail`; one made inside it keeps its instance, as dotty's owning state makes it permanent),
    /// `usize::MAX` where none is open.
    pub(super) fn attempt_floor(&self, v: crate::types::TVarId) -> usize {
        self.attempts.stack.iter().find(|o| !self.tvars.made_since(v, o.vars as usize)).map_or(usize::MAX, |o| o.trail as usize)
    }

    /// Begins an attempt.
    #[inline]
    pub(super) fn attempt(&mut self) -> Mark {
        self.attempts.seq += 1;
        let seq = self.attempts.seq;
        let m = Mark {
            seq,
            outer: self.attempts.open,
            trail: self.trail.len() as u32,
            vars: self.tvars.len() as u32,
            syms: self.syms.syms.len() as u32,
            diags: self.diags.items.len() as u32,
            error_nodes: self.error_nodes,
            index: self.index_mark(),
        };
        self.attempts.open = seq;
        self.attempts.stack.push(Open { seq, at: [UNTAKEN; RARE], trail: m.trail, vars: m.vars });
        m
    }

    /// The attempt stands: what it wrote is the enclosing attempt's.
    #[inline]
    pub(super) fn close(&mut self, m: Mark) {
        self.end_attempt(&m);
    }

    /// A write to a rarely written journal of length `len` is about to be made: the open
    /// attempts that have not seen one take their position there.
    #[inline]
    pub(super) fn note_rare(&mut self, j: Rare, len: usize) {
        for open in self.attempts.stack.iter_mut().rev() {
            if open.at[j as usize] != UNTAKEN {
                break;
            }
            open.at[j as usize] = len as u32;
        }
    }

    /// A macro's info message is about to be held (`Worker::infos`).
    pub fn note_info(&mut self) {
        if let Some(len) = self.infos.as_ref().map(|i| i.len()) {
            self.note_rare(Rare::Infos, len);
        }
    }

    /// Whether the attempt reported an error, or typed an error node, past `m`: what work done
    /// on demand for an older definition reported is that definition's, not the attempt's.
    pub(super) fn attempt_failed(&self, m: &Mark) -> bool {
        self.error_nodes > m.error_nodes || self.attempt_reported_error(m)
    }

    /// `attempt_failed` of what the attempt `m` reported before the diagnostics' count `diags` and
    /// typed before the error nodes' count `error_nodes`.
    pub(super) fn attempt_failed_before(&self, m: &Mark, diags: usize, error_nodes: u32) -> bool {
        if error_nodes > m.error_nodes {
            return true;
        }
        let from = m.diags as usize;
        let to = diags.min(self.diags.items.len());
        if !self.diags.items.get(from..to).is_some_and(|items| items.iter().any(|d| !d.is_warning)) {
            return false;
        }
        let kept = self.promoted_positions(m, |p| p.diags, m.diags);
        (from..to).any(|i| !self.diags.items[i].is_warning && kept.binary_search(&i).is_err() && !self.attempts.late.contains(&(i as u32)))
    }

    /// Whether the attempt reported an error of its own past `m`, the error nodes it typed aside:
    /// the test of a library val's typing against scalac's type (`type_inferred_val`), as on
    /// master, a type of the body the reader could not convert being an error node that reports
    /// nothing (`TyExpr::Error`).
    pub(super) fn attempt_reported_error(&self, m: &Mark) -> bool {
        let from = m.diags as usize;
        let reported = self.diags.items.get(from..).is_some_and(|items| items.iter().any(|d| !d.is_warning));
        if !reported || (self.attempts.promoted.is_empty() && self.attempts.late.is_empty()) {
            return reported;
        }
        let kept = self.promoted_positions(m, |p| p.diags, m.diags);
        self.diags.items.iter().enumerate().skip(from).any(|(i, d)| !d.is_warning && kept.binary_search(&i).is_err() && !self.attempts.late.contains(&(i as u32)))
    }

    /// Whether the attempt told an error of the typer's own past `m`: one it reported (`attempt_reported_error`)
    /// that the reference's typer reports too: no `Diagnostic::dependent` (an error of what an unresolved import or
    /// malformed syntax left unknown, told at its cause: an error type there that reports nothing) and no record of
    /// a phase after the reference's typer: one marked so (`Diagnostic::late`: a default getter's refusal, a tuple's
    /// index) or one whose producer named a later phase's group (`Group::after_typer`: `RefChecks`' "object
    /// creation impossible", "needs to be abstract", an override's refusal): the reference's typer has typed the
    /// tree and goes on, and its `tryEither` asks its reporter's errors, where no later phase has reported.
    pub(super) fn attempt_told_error(&self, m: &Mark) -> bool {
        let from = m.diags as usize;
        let told = |d: &crate::source::Diagnostic| !d.is_warning && !d.dependent && !d.late && !d.position.group.after_typer();
        let reported = self.diags.items.get(from..).is_some_and(|items| items.iter().any(told));
        if !reported || (self.attempts.promoted.is_empty() && self.attempts.late.is_empty()) {
            return reported;
        }
        let kept = self.promoted_positions(m, |p| p.diags, m.diags);
        self.diags.items.iter().enumerate().skip(from).any(|(i, d)| told(d) && kept.binary_search(&i).is_err() && !self.attempts.late.contains(&(i as u32)))
    }

    /// The attempt goes: what it wrote is taken back, but for what is not its own.
    pub(super) fn retract(&mut self, m: Mark) {
        self.retract_trail(m.trail as usize, m.vars as usize);
        self.error_nodes = m.error_nodes;
        let at = self.attempts.stack.last().map_or([UNTAKEN; RARE], |o| o.at);
        if self.keeps_promoted(&m, &at) {
            self.retract_keeping_promoted(&m, &at);
        } else {
            if !self.attempts.late.is_empty() {
                self.attempts.late.retain(|&i| i < m.diags);
            }
            if self.diags.items.len() > m.diags as usize {
                self.drop_diagnostics(m.diags as usize);
            }
            self.index_drop(m.index);
            if at.iter().any(|&a| a != UNTAKEN) {
                let none: &[usize] = &[];
                self.cut_rare(&at, &[none, none, none, none, none]);
            }
            self.drop_promoted_past(&m, &at);
        }
        self.end_attempt(&m);
    }

    /// The attempt ends with what it reported kept and its constraints undone: a failure that is
    /// reported where it happened and stops what was being tried (an inline match's guard whose
    /// expansion failed, `reduce_inline_match`).
    pub(super) fn close_without_constraints(&mut self, m: Mark) {
        self.retract_trail(m.trail as usize, m.vars as usize);
        self.end_attempt(&m);
    }

    /// The attempt is taken out whole, for `restore` to put back: dotty's failed state kept
    /// aside while another attempt is tried, then committed after all.
    pub(super) fn set_aside(&mut self, m: Mark) -> SetAside {
        let redo = self.set_aside_trail(m.trail as usize, m.vars as usize);
        let error_nodes = self.error_nodes - m.error_nodes;
        self.error_nodes = m.error_nodes;
        let at = self.attempts.stack.last().map_or([UNTAKEN; RARE], |o| o.at);
        let keeps = self.keeps_promoted(&m, &at);
        let kept_diags = if keeps { self.promoted_positions(&m, |p| p.diags, m.diags) } else { Vec::new() };
        let kept_records = if keeps { self.promoted_positions(&m, |p| p.records, m.index.records() as u32) } else { Vec::new() };
        let kept_rare = if keeps { self.promoted_rare(&m, &at) } else { Default::default() };
        let late = self.split_late(m.diags, &kept_diags);
        let diags = split_except(&mut self.diags.items, m.diags as usize, &kept_diags);
        let index = self.index_take_except(m.index, &kept_records);
        let (infos, matches, bounds, rewrites, pending) = self.cut_rare(&at, &[kept_rare[0].as_slice(), kept_rare[1].as_slice(), kept_rare[2].as_slice(), kept_rare[3].as_slice(), kept_rare[4].as_slice()]);
        if keeps {
            self.relocate_promoted(&m, &at, &kept_diags, &kept_records, &kept_rare);
        } else {
            self.drop_promoted_past(&m, &at);
        }
        self.end_attempt(&m);
        SetAside { redo, diags, late, index, error_nodes, infos, matches, bounds, rewrites, pending }
    }

    /// The late diagnostics (`reports_late`) once those from `from` on but the ones at the
    /// positions `kept` are taken out: a kept one's position where it stands then, and the
    /// positions of the taken ones among the taken, which `restore` puts back late.
    fn split_late(&mut self, from: u32, kept: &[usize]) -> Vec<u32> {
        if self.attempts.late.is_empty() {
            return Vec::new();
        }
        let mut aside = Vec::new();
        let late = std::mem::take(&mut self.attempts.late);
        for i in late {
            if i < from {
                self.attempts.late.push(i);
            } else if kept.binary_search(&(i as usize)).is_ok() {
                self.attempts.late.push(moved(i, from, kept));
            } else {
                aside.push(i - from - kept.partition_point(|&k| (k as u32) < i) as u32);
            }
        }
        aside
    }

    /// The given the prefix resolved for the zonked `target`, or for the parameter `param` where its
    /// target was open (`Attempts::inferred`), taken by the application of `sym` it is for.
    pub(super) fn inferred_hit(&mut self, sym: crate::types::SymId, target: crate::types::TypeId, param: crate::types::SymId) -> Option<(crate::tir::TExprId, crate::types::TypeId)> {
        if self.attempts.inferred.is_empty() || self.attempts.inferred_for != Some((sym, self.app_depth)) {
            return None;
        }
        let target = self.zonk(target);
        // A given the prefix found for an open target is its parameter's: the application's target
        // takes the variables' instances the search fixed.
        let i = match self.attempts.inferred.iter().position(|&(t, _, _, _, _)| t == target) {
            Some(i) => i,
            None => self.attempts.inferred.iter().position(|&(_, p, _, _, _)| p == Some(param))?,
        };
        let (_, open, te, ty, aside) = self.attempts.inferred.remove(i);
        self.restore(aside);
        if open.is_some() {
            self.is_sub(ty, target);
        }
        Some((te, ty))
    }

    /// Puts back what `set_aside` took out, into the attempt open now.
    pub(super) fn restore(&mut self, s: SetAside) {
        self.replay(s.redo);
        let base = self.diags.items.len() as u32;
        self.attempts.late.extend(s.late.iter().map(|&i| base + i));
        self.diags.extend(s.diags);
        self.error_nodes += s.error_nodes;
        self.index_put_back(s.index);
        self.restore_rare(s.infos, s.matches, s.bounds, s.rewrites, s.pending);
    }

    fn restore_rare(&mut self, infos: Vec<InfoMessage>, matches: Vec<DeferredMatch>, bounds: Vec<DeferredBound>, rewrites: Vec<Rewrite>, pending: Vec<PendingInline>) {
        if !infos.is_empty() {
            if let Some(len) = self.infos.as_ref().map(|i| i.len()) {
                self.note_rare(Rare::Infos, len);
                self.infos.as_mut().unwrap().extend(infos);
            }
        }
        if !matches.is_empty() {
            self.note_rare(Rare::DeferredMatches, self.deferred_matches.len());
            self.deferred_matches.extend(matches);
        }
        if !bounds.is_empty() {
            self.note_rare(Rare::DeferredBounds, self.deferred_bounds.len());
            self.deferred_bounds.extend(bounds);
        }
        if !pending.is_empty() {
            self.note_rare(Rare::Pending, self.attempts.pending.len());
            self.attempts.pending.extend(pending);
        }
        for r in rewrites {
            match r {
                Rewrite::Expr(te, value) => self.rewrite_expr(te, value),
                Rewrite::Type(te, ty) => {
                    self.journal_type(te);
                    self.prog.restore_type(te, ty);
                }
                Rewrite::Consumed(node, _, held) => {
                    self.consume_pending(node);
                    if let Some(p) = self.attempts.pending.iter_mut().rev().find(|p| p.node == node) {
                        p.held = held;
                    }
                }
            }
        }
    }

    /// Rewrites the node `te` in place, its prior value journaled while an attempt is open and,
    /// for a node that existed when the round opened, while the inlining phase records a file's
    /// round (`Inlining::rewrite_log`, `Worker::round_holds`).
    pub(super) fn rewrite_expr(&mut self, te: crate::tir::TExprId, value: crate::tir::TExpr) {
        if self.attempts.open != 0 {
            let len = self.attempts.rewrites.len();
            self.note_rare(Rare::Rewrites, len);
            let prior = self.prog.expr(te);
            self.attempts.rewrites.push(Rewrite::Expr(te, prior));
        }
        if self.inlining.rewrite_log.is_some() && self.round_holds(te) {
            let prior = self.prog.expr(te);
            if let Some(log) = self.inlining.rewrite_log.as_mut() {
                log.push(super::inlining::Prior::Expr(te, prior));
            }
        }
        self.prog.rewrite(te, value);
    }

    /// Records the type of an existing node `te` as `ty` in place, its prior type journaled while
    /// an attempt is open (a conversion candidate's numeric widening of its receiver).
    pub(super) fn retype_expr(&mut self, te: crate::tir::TExprId, ty: crate::types::TypeId) {
        self.journal_type(te);
        self.prog.set_type(te, ty);
    }

    fn journal_type(&mut self, te: crate::tir::TExprId) {
        if self.inlining.rewrite_log.is_some() && self.prog.record_types && self.round_holds(te) {
            let prior = self.prog.type_or_aside(te);
            if let Some(log) = self.inlining.rewrite_log.as_mut() {
                log.push(super::inlining::Prior::Type(te, prior));
            }
        }
        if self.attempts.open != 0 && self.prog.record_types {
            let len = self.attempts.rewrites.len();
            self.note_rare(Rare::Rewrites, len);
            let prior = self.prog.type_or_aside(te);
            self.attempts.rewrites.push(Rewrite::Type(te, prior));
        }
    }

    /// Work done on demand for `def` begins: what it writes is the definition's. A library
    /// body's diagnostics (a definition read from TASTy, which scalac typed) are teq's own
    /// limits, not the program's: they stay the attempt's that demanded the body, as on master,
    /// whose retries dropped them with what they gave up.
    #[inline]
    pub(super) fn promote_begin(&mut self, def: crate::types::SymId) -> Option<PromoteMark> {
        if self.attempts.open == 0 {
            return None;
        }
        self.attempts.demanded = self.attempts.demanded.wrapping_add(1);
        // A definition a library body makes as it is typed (a member of its anonymous class) is
        // the library's as well: what its typing reports stays the attempt's, as a library
        // member's does, where scalac typed the body (cats' `catsStdInstancesForStream`).
        let library = self.is_library_member(def) || self.in_jar(self.syms.sym(def).file);
        let diags_kept = !library;
        // A definition of the std or a library entered on demand inside an attempt is no code
        // of the attempt's, and outlives it: its work is kept by every attempt (a macro's run
        // that types `ArrayBuffer.empty` and fails keeps its expanded `emptyBuffer`).
        let made = if library || self.source(self.syms.sym(def).file).is_std { 0 } else { def.0 + 1 };
        let mut p = self.promote_mark(Keep::Made(made), diags_kept);
        self.hold_file_too(&mut p, self.syms.sym(def).file);
        Some(p)
    }

    fn promote_mark(&self, keep: Keep, diags_kept: bool) -> PromoteMark {
        let capture = match self.prog.capture.as_deref() {
            Some(c) => {
                let unit = self.typing_unit();
                let (m, ch) = c.mark(unit);
                [Some((unit, (m as u32, ch as u32))), None]
            }
            None => [None, None],
        };
        PromoteMark {
            keep,
            diags_kept,
            diags: self.diags.items.len() as u32,
            records: self.index_mark().records() as u32,
            marks: self.unused.journal_len(),
            rare: self.rare_lens(),
            capture,
            vars: self.tvars.len() as u32,
            nodes: self.prog.exprs.len() as u32,
        }
    }

    /// The definition's work records in its own file too, where it is typed in its own place
    /// (`where_made`, `type_body`).
    fn hold_file_too(&self, p: &mut PromoteMark, file: crate::source::FileId) {
        let Some(c) = self.prog.capture.as_deref() else { return };
        if p.capture[0].is_some_and(|(u, _)| u == file) {
            return;
        }
        let (m, ch) = c.mark(file);
        p.capture[1] = Some((file, (m as u32, ch as u32)));
    }

    /// What the work recorded in the capture is held while an attempt that keeps it is open
    /// (`Capture::held`).
    fn hold_capture(&mut self, p: &PromoteMark) {
        // An argument's typing a cache retains (`Keep::Since` of a cache: its diagnostics go with the
        // attempt) is the try's own typing here: its variables are the try's, which its retraction
        // undoes, so its records are not held, and a body that keeps such an argument is withheld
        // (the reference types it in the prototype's own state and instantiates what that state
        // made: `FunProto.typedArgs`).
        if matches!(p.keep, Keep::Since(_)) && !p.diags_kept {
            return;
        }
        let Some(c) = self.prog.capture.as_deref() else { return };
        let grew: Vec<(crate::source::FileId, u32, u32, u32, u32)> = p
            .capture
            .iter()
            .flatten()
            .copied()
            .filter_map(|(unit, (m, ch))| {
                let (now_m, now_ch) = c.mark(unit);
                (now_m as u32 > m || now_ch as u32 > ch).then_some((unit, m, now_m as u32, ch, now_ch as u32))
            })
            .collect();
        if grew.is_empty() {
            return;
        }
        // The work's trees are made final first, as the reference's completer types a body in the
        // definition's own state (`Namer.Completer.creationContext`): what it left open is
        // instantiated, and its nodes' types and its records are zonked, so that a try's
        // retraction, which undoes the variables' solutions, leaves its trees as typed.
        self.force_open_vars(p.vars as usize);
        self.settle_node_types(p.nodes as usize);
        for &(unit, m, now_m, _, _) in &grew {
            self.zonk_capture_range(unit, m as usize, now_m as usize);
        }
        let keep = match p.keep {
            Keep::Made(m) => crate::tir::capture::HoldKeep::Made(m),
            Keep::Since(s) => crate::tir::capture::HoldKeep::Since(s),
        };
        let Some(c) = self.prog.capture.as_deref_mut() else { return };
        for (unit, m, now_m, ch, now_ch) in grew {
            c.held.push(crate::tir::capture::Held { unit, made: (m, now_m), changed: (ch, now_ch), keep });
        }
    }

    /// Work done on demand ends: its entries are kept by the retraction of every open attempt
    /// that began after its definition was made.
    #[inline]
    pub(super) fn promote_end(&mut self, p: Option<PromoteMark>) {
        let Some(p) = p else { return };
        // Its unused-import marks are settled, out of every attempt's reach (as a body typed on
        // demand settles its own, `check.rs`).
        if self.unused.on() {
            self.unused.settle_since(p.marks);
        }
        if p.capture[0].is_some() {
            self.hold_capture(&p);
        }
        let lens = self.rare_lens();
        let diags_end = if p.diags_kept { self.diags.items.len() as u32 } else { p.diags };
        let promoted = Promoted {
            keep: p.keep,
            diags: (p.diags, diags_end),
            records: (p.records, self.index_mark().records() as u32),
            rare: std::array::from_fn(|j| (p.rare[j], lens[j])),
        };
        let wrote = promoted.diags.0 < promoted.diags.1
            || promoted.records.0 < promoted.records.1
            || promoted.rare.iter().any(|&(a, b)| a < b);
        if wrote {
            self.attempts.promoted.push(promoted);
        }
    }

    fn rare_lens(&self) -> [u32; RARE] {
        [
            self.infos.as_ref().map_or(0, |i| i.len() as u32),
            self.deferred_matches.len() as u32,
            self.deferred_bounds.len() as u32,
            self.attempts.rewrites.len() as u32,
            self.attempts.pending.len() as u32,
        ]
    }

    /// Whether a range of the index's journal is kept by its positions (`Promoted::records`): work done on demand
    /// inside an open attempt.
    pub(super) fn keeps_promoted_records(&self) -> bool {
        !self.attempts.promoted.is_empty()
    }

    /// The journal's records from position `from` on were moved together (`index_keep_body` took a definition's own
    /// names out from among them): the record that stood at `from + i` stands at `moved[i]`, one taken out where the
    /// next that stayed stands, and `end` is past the last. The promoted ranges follow their records, so that a
    /// retraction keeps the work they hold and not what came to stand at their old positions.
    pub(super) fn promoted_records_moved(&mut self, from: u32, moved: &[u32], end: u32) {
        let at = |x: u32| if x < from { x } else { moved.get((x - from) as usize).copied().unwrap_or(end) };
        for p in self.attempts.promoted.iter_mut() {
            p.records = (at(p.records.0), at(p.records.1));
        }
    }

    /// The attempt `m` is over: it leaves the stack, and with the outermost one the promoted
    /// ranges are no attempt's to keep any more.
    #[inline]
    fn end_attempt(&mut self, m: &Mark) {
        debug_assert!(self.attempts.stack.last().map(|o| o.seq) == Some(m.seq), "an attempt ends that is not the innermost open one");
        self.attempts.stack.pop();
        self.attempts.open = m.outer;
        if m.outer == 0 {
            if !self.attempts.promoted.is_empty() {
                self.attempts.promoted.clear();
            }
            if let Some(c) = self.prog.capture.as_deref_mut() {
                if !c.held.is_empty() {
                    c.held.clear();
                }
            }
            if !self.attempts.late.is_empty() {
                self.attempts.late.clear();
            }
            if !self.attempts.rewrites.is_empty() {
                self.attempts.rewrites.clear();
            }
            if !self.attempts.pending.is_empty() && self.var_frames.is_empty() {
                let file = self.env.file;
                self.end_unit(0, file);
            }
        }
    }

    /// Pops the trail to `mark`, undoing each entry but the instances of the variables made past
    /// `vars`: an instance the attempt gave its own variable is permanent, as dotty's owning
    /// state makes it, while a bound the attempt put on one goes with the attempt's constraint
    /// (dotty keeps it in the dropped state alone), so that a variable the attempt left open is
    /// open and unbounded for whatever scans the variables made since (`solve_application_vars`).
    fn retract_trail(&mut self, mark: usize, vars: usize) {
        while self.trail.len() > mark {
            match self.trail.pop().unwrap() {
                Undo::Inst(v) => {
                    if !self.tvars.made_since(v, vars) {
                        self.tvars[v].inst = None;
                    }
                }
                Undo::Lower(v) => {
                    self.tvars[v].lower.pop();
                }
                Undo::Upper(v) => {
                    self.tvars[v].upper.pop();
                }
                Undo::Dep(v) => {
                    self.tvars[v].pop_dep();
                }
                // Given back whatever stays of the instance: the entries the trail undoes below
                // this one pop the list (`Undo::Dep`).
                Undo::DropDeps(v) => {
                    let deps = self.dropped_deps.pop().expect("the dropped dependencies");
                    self.tvars[v].restore_deps(deps);
                }
            }
        }
    }

    /// `retract_trail` that returns what it undid, for `replay`.
    fn set_aside_trail(&mut self, mark: usize, vars: usize) -> Vec<Redo> {
        let mut undone = Vec::with_capacity(self.trail.len().saturating_sub(mark));
        while self.trail.len() > mark {
            undone.push(match self.trail.pop().unwrap() {
                Undo::Inst(v) => {
                    if self.tvars.made_since(v, vars) {
                        continue;
                    }
                    Redo::Inst(v, self.tvars[v].inst.take().unwrap())
                }
                Undo::Lower(v) => Redo::Lower(v, self.tvars[v].lower.pop().unwrap()),
                Undo::Upper(v) => Redo::Upper(v, self.tvars[v].upper.pop().unwrap()),
                Undo::Dep(v) => Redo::Dep(v, self.tvars[v].pop_dep().unwrap()),
                Undo::DropDeps(v) => {
                    let deps = self.dropped_deps.pop().expect("the dropped dependencies");
                    self.tvars[v].restore_deps(deps);
                    // A permanent instance is not replayed (`Undo::Inst`), nor is its drop.
                    if self.tvars.made_since(v, vars) {
                        continue;
                    }
                    Redo::DropDeps(v)
                }
            });
        }
        undone
    }

    /// Takes each rarely written journal from the attempt's position in it on out, but the
    /// positions `kept`: what it took, by journal.
    #[allow(clippy::type_complexity)]
    fn cut_rare(
        &mut self,
        at: &[u32; RARE],
        kept: &[&[usize]; RARE],
    ) -> (Vec<InfoMessage>, Vec<DeferredMatch>, Vec<DeferredBound>, Vec<Rewrite>, Vec<PendingInline>) {
        let infos = match (at[Rare::Infos as usize], self.infos.as_mut()) {
            (a, Some(infos)) if a != UNTAKEN => split_except(infos, a as usize, kept[0]),
            _ => Vec::new(),
        };
        let a = at[Rare::DeferredMatches as usize];
        let matches = if a != UNTAKEN { split_except(&mut self.deferred_matches, a as usize, kept[1]) } else { Vec::new() };
        let a = at[Rare::DeferredBounds as usize];
        let bounds = if a != UNTAKEN { split_except(&mut self.deferred_bounds, a as usize, kept[2]) } else { Vec::new() };
        // A rewritten node gets its prior value back, newest first; what it was given is kept for
        // `restore`.
        let a = at[Rare::Rewrites as usize];
        let mut rewrites = Vec::new();
        if a != UNTAKEN {
            let undone = split_except(&mut self.attempts.rewrites, a as usize, kept[3]);
            for r in undone.into_iter().rev() {
                match r {
                    Rewrite::Expr(te, prior) => {
                        rewrites.push(Rewrite::Expr(te, self.prog.expr(te)));
                        self.prog.rewrite(te, prior);
                    }
                    Rewrite::Type(te, prior) => {
                        rewrites.push(Rewrite::Type(te, self.prog.type_or_aside(te)));
                        self.prog.restore_type(te, prior);
                    }
                    Rewrite::Consumed(node, call, _) => {
                        let mut held = Vec::new();
                        if let Some(p) = self.attempts.pending.iter_mut().rev().find(|p| p.node == node) {
                            if p.call.is_none() {
                                p.call = call.map(|c| *c);
                                held = std::mem::take(&mut p.held);
                            }
                        }
                        rewrites.push(Rewrite::Consumed(node, None, held));
                    }
                }
            }
            rewrites.reverse();
        }
        let a = at[Rare::Pending as usize];
        let pending = if a != UNTAKEN { split_except(&mut self.attempts.pending, a as usize, kept[4]) } else { Vec::new() };
        (infos, matches, bounds, rewrites, pending)
    }

    /// Whether a promoted range lies past the attempt for a definition made before it began:
    /// one its retraction keeps.
    #[inline]
    fn keeps_promoted(&self, m: &Mark, at: &[u32; RARE]) -> bool {
        !self.attempts.promoted.is_empty() && self.attempts.promoted.iter().any(|p| Self::kept_by(p, m, at))
    }

    fn kept_by(p: &Promoted, m: &Mark, at: &[u32; RARE]) -> bool {
        p.keep.by(m)
            && (p.diags.1 > m.diags
                || p.records.1 > m.index.records() as u32
                || (0..RARE).any(|j| at[j] != UNTAKEN && p.rare[j].1 > at[j]))
    }

    /// The positions from `from` on of a journal that the ranges `range` of the promoted work
    /// kept by `m` hold, ascending.
    fn promoted_positions(&self, m: &Mark, range: impl Fn(&Promoted) -> (u32, u32), from: u32) -> Vec<usize> {
        let mut kept = Vec::new();
        for p in self.attempts.promoted.iter().filter(|p| p.keep.by(m)) {
            let (a, b) = range(p);
            kept.extend((a.max(from) as usize)..b as usize);
        }
        kept.sort_unstable();
        kept.dedup();
        kept
    }

    fn promoted_rare(&self, m: &Mark, at: &[u32; RARE]) -> [Vec<usize>; RARE] {
        std::array::from_fn(|j| if at[j] == UNTAKEN { Vec::new() } else { self.promoted_positions(m, |p| p.rare[j], at[j]) })
    }

    /// Forgets the promoted ranges past `m`: their entries went with the attempt.
    fn drop_promoted_past(&mut self, m: &Mark, at: &[u32; RARE]) {
        if !self.attempts.promoted.is_empty() {
            let records = m.index.records() as u32;
            self.attempts.promoted.retain(|p| {
                p.diags.1 <= m.diags && p.records.1 <= records && (0..RARE).all(|j| at[j] == UNTAKEN || p.rare[j].1 <= at[j])
            });
        }
    }

    /// The promoted ranges kept by `m`, moved to where their entries stand once the attempt's own
    /// are gone; the others past `m` are forgotten.
    fn relocate_promoted(&mut self, m: &Mark, at: &[u32; RARE], kept_diags: &[usize], kept_records: &[usize], kept_rare: &[Vec<usize>; RARE]) {
        let records = m.index.records() as u32;
        let mut out = Vec::with_capacity(self.attempts.promoted.len());
        for p in self.attempts.promoted.iter() {
            let past = p.diags.1 > m.diags || p.records.1 > records || (0..RARE).any(|j| at[j] != UNTAKEN && p.rare[j].1 > at[j]);
            if !past {
                out.push(*p);
            } else if p.keep.by(m) {
                let mv = |(a, b): (u32, u32), from: u32, kept: &[usize]| (moved(a, from, kept), moved(b, from, kept));
                out.push(Promoted {
                    keep: p.keep,
                    diags: mv(p.diags, m.diags, kept_diags),
                    records: mv(p.records, records, kept_records),
                    rare: std::array::from_fn(|j| if at[j] == UNTAKEN { p.rare[j] } else { mv(p.rare[j], at[j], &kept_rare[j]) }),
                });
            }
        }
        self.attempts.promoted = out;
    }

    /// `retract` where work done on demand for older definitions wrote past `m`: its entries
    /// stay, in their order, and the attempt's own go.
    #[cold]
    #[inline(never)]
    fn retract_keeping_promoted(&mut self, m: &Mark, at: &[u32; RARE]) {
        let kept_diags = self.promoted_positions(m, |p| p.diags, m.diags);
        let kept_records = self.promoted_positions(m, |p| p.records, m.index.records() as u32);
        let kept_rare = self.promoted_rare(m, at);
        self.split_late(m.diags, &kept_diags);
        let dropped = split_except(&mut self.diags.items, m.diags as usize, &kept_diags);
        // The census of what the dropped ones counted, as `discard_diagnostics` takes it back.
        let len = self.diags.items.len();
        self.diags.extend(dropped);
        self.discard_counted(len);
        self.index_drop_except(m.index, &kept_records);
        self.cut_rare(at, &[kept_rare[0].as_slice(), kept_rare[1].as_slice(), kept_rare[2].as_slice(), kept_rare[3].as_slice(), kept_rare[4].as_slice()]);
        self.relocate_promoted(m, at, &kept_diags, &kept_records, &kept_rare);
    }
}
