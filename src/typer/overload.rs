//! Overloaded methods: which alternatives a name stands for in a class that inherits some of
//! them, and which one a reference means. Resolution follows SLS 6.26.3 as dotc's
//! `resolveOverloaded` reads it: alternatives that fit the shape of the call, then those the typed
//! arguments are compatible with, then the most specific one. An argument is typed once; a
//! function literal without parameter types is judged by its shape and typed against the
//! alternative that was chosen.

use super::apply::{ArgList, ArgSrc, Callee, MethodCall};
use super::check::Agreement;
use super::profile::{About, Kind, Outcome};
use super::Worker;
use crate::ast::{Expr, ListRef, Stmt, TyExpr};
use crate::intern::{FxMap, Name};
use crate::names;
use crate::source::{FileId, Span};
use crate::symbols::*;
use crate::tir::*;
use crate::types::*;
use std::sync::Arc;

/// One alternative as the receiver sees it.
pub(super) struct Alt {
    pub sym: SymId,
    pub sig: Arc<MethodSig>,
    pub owner_subst: Subst,
    /// Set for the constructor of the case class whose companion the receiver is, which
    /// `C(args)` and `C.apply` mean next to the `apply` methods of the companion, as the `apply`
    /// scalac synthesizes; `sym` is an `apply` of the companion then.
    pub ctor: Option<ClassId>,
    /// The joint information `sig` is, of an intersection's alternative met with its match
    /// (`subtype::intersection_denotations`), which its application types it by.
    pub info: super::subtype::JointInfo,
    /// The place of an intersection's alternative among the denotations the meet made, the
    /// order dotty lists them in (`MultiDenotation.alternatives`).
    pub denoted: Option<u32>,
    /// A refinement's alternative (`subtype::refinement_alternative`): its own information,
    /// which a message shows, `sig` being the one every refinement's alternative of the set has.
    pub refined: Option<Arc<MethodSig>>,
}

/// The packages and classes around a definition, each name followed by `_`, as a qualified
/// erased signature writes them (`scala_Int`).
fn owner_path(syms: &Symbols, interner: &crate::intern::Interner, owner: Owner, out: &mut String) {
    match owner {
        Owner::Package(p) => {
            let info = syms.pkg(p);
            if let Some(parent) = info.parent {
                owner_path(syms, interner, Owner::Package(parent), out);
                out.push_str(interner.get(info.name));
                out.push('_');
            }
        }
        Owner::Class(c) => {
            let info = syms.class(c);
            owner_path(syms, interner, info.owner, out);
            out.push_str(interner.get(info.name));
            out.push('_');
        }
        Owner::Local => {}
    }
}

fn overload_outcome(choice: &Result<usize, Failure>) -> Outcome {
    match choice {
        Ok(_) => Outcome::Found,
        Err(Failure::Ambiguous(_)) => Outcome::Ambiguous,
        Err(_) => Outcome::NotFound,
    }
}

impl Alt {
    /// The parameter clauses that take argument lists, in order.
    fn explicit_clauses(&self) -> impl Iterator<Item = &ClauseSig> {
        self.sig.clauses.iter().filter(|c| !c.is_using)
    }

    fn clause(&self, k: usize) -> Option<&ClauseSig> {
        self.explicit_clauses().nth(k)
    }

    fn is_method(&self) -> bool {
        self.explicit_clauses().next().is_some()
    }

    fn has_defaults(&self) -> bool {
        self.sig.clauses.iter().any(|c| c.params.iter().any(|p| p.has_default))
    }

    /// The clause the `j`-th of the `using` lists written after the `k`-th explicit list takes (`None`:
    /// the lists written before every explicit one): the `j`-th clause past that explicit clause, where it
    /// and the clauses between are using or implicit ones, as dotty's `resolve` keeps for a `using` list
    /// the alternatives whose next clause is implicit (`ApplyKind.Using`).
    fn using_clause_after(&self, k: Option<usize>, j: usize) -> Option<&ClauseSig> {
        let start = match k {
            None => 0,
            Some(k) => self.sig.clauses.iter().enumerate().filter(|(_, c)| !c.is_using).nth(k)?.0 + 1,
        };
        let taken = self.sig.clauses.get(start..=start + j)?;
        taken.iter().all(|c| c.is_using).then(|| &taken[j])
    }
}

#[derive(Clone, Copy, PartialEq)]
enum Shape {
    Plain,
    /// A function literal that leaves a parameter type open, with its arity; a `{ case ... }`
    /// literal fits a function of any arity.
    Lambda(usize, bool),
    /// A context function literal (`x ?=> e`) that leaves a parameter type open: its shape is a
    /// context function of its arity (dotty's `typeShape`, `isContextual`).
    ContextLambda(usize),
    Splice,
}

#[derive(Clone, Copy)]
struct ArgShape {
    name: Option<Name>,
    shape: Shape,
}

/// What the arguments of one list are, once those that can be typed on their own are typed.
struct ListInfo {
    shapes: Vec<ArgShape>,
    types: Vec<Option<TypeId>>,
    /// The literal type of an argument that is a literal typed without an expected type, whose
    /// type teq widens where dotty's typer keeps its `ConstantType`: what a parameter that takes
    /// the literal and not its class is applicable to (`f(k: "k")` beside `f(k: "v")`). Empty
    /// where no argument is such a literal.
    literals: Vec<Option<TypeId>>,
    /// The function literals that were typed with the parameter types the candidates agree on,
    /// each with its type and the type of its result.
    lambdas: Vec<Option<(TExprId, TypeId, TypeId)>>,
    /// The names an argument's value comes out of, each with its node and the candidates that
    /// take a function of it, recorded once the resolution says which candidates remain
    /// (`resolve_overloaded`): index sessions alone.
    function_names: Vec<(crate::ast::ExprId, TExprId, Vec<usize>)>,
}

/// The parameter each argument of a list goes to.
enum Mapping {
    /// Argument `j` goes to parameter `j`: positional arguments, one per parameter.
    InOrder,
    To(Vec<usize>),
}

impl Mapping {
    #[inline]
    fn param(&self, arg: usize) -> usize {
        match self {
            Mapping::InOrder => arg,
            Mapping::To(params) => params[arg],
        }
    }
}

enum Failure {
    NoneApplicable,
    Ambiguous(Vec<usize>),
}

/// The extractor `select_unapply` chose: an `unapply` method, or a case class's synthetic one,
/// whose pattern reads the class's fields.
#[derive(Clone, Copy)]
pub(super) enum Unapply {
    Method(SymId),
    Synthetic,
}

/// A reference to an overloaded name that no alternative answers.
pub(super) struct Unresolved {
    pub msg: String,
    pub lists: Vec<ArgList>,
    pub none_applicable: bool,
    /// An alternative whose header the parser could not complete was left out, which may have
    /// been the one meant: the failure is reported as dependent.
    pub dependent: bool,
}

impl<'a> Worker<'a> {
    // ---- the alternatives of a name in a class ----

    /// The `k`-th alternative that `b` itself defines for `name`.
    #[inline]
    pub(super) fn own_alternative(&self, b: ClassId, name: Name, k: usize) -> Option<SymId> {
        let info = self.syms.class(b);
        if !info.may_have(name) {
            debug_assert!(!info.members.contains_key(&name), "the names mask of {} lacks {}", self.class_path(b), self.name_str(name));
            return None;
        }
        let &entry = info.members.get(&name)?;
        match self.syms.alternatives(entry) {
            Some(alts) => alts.iter().copied().filter(|&a| self.syms.sym(a).owner == Owner::Class(b)).nth(k),
            None => (k == 0).then_some(entry),
        }
    }

    /// Settles the entry `entry` of `c`, whose name an ancestor has methods for: the inherited
    /// ones that no alternative of `c` overrides join it. `None` when the entry stood for
    /// nothing but one inherited method, which the lookup then finds where it is defined.
    #[cold]
    #[inline(never)]
    pub(super) fn merge_inherited(&mut self, c: ClassId, entry: SymId) -> Option<SymId> {
        // The entry, its alternatives and what it meets in the ancestors are records of the
        // shared region unless the whole hierarchy is the body's own.
        if !self.forked {
            return self.merge_inherited_unlocked(c, entry);
        }
        // A program class's entry is compared outside the loader's lock, where a signature
        // another worker holds is waited for, and the merged set is made under it;
        // two workers settling the entry at once compare alike, and
        // the second finds it settled.
        if self.program_file(self.syms.class(c).file) && crate::shared::lock_depth() == 0 {
            self.merging.push(entry);
            let all = self.merged_alternatives(c, entry);
            self.merging.pop();
            return self.with_loader(|w| {
                if !w.syms.sym(entry).merge_pending {
                    let name = w.syms.sym(entry).name;
                    return w.syms.class(c).members.get(&name).copied();
                }
                let settled = w.settle_merged(c, entry, all);
                w.syms.sym_mut(entry).merge_pending = false;
                settled
            });
        }
        self.with_loader(|w| {
            // Another worker settled the entry between the caller's look at it and the
            // lock: what the class holds for the name now is the settled entry.
            if !w.syms.sym(entry).merge_pending {
                let name = w.syms.sym(entry).name;
                return w.syms.class(c).members.get(&name).copied();
            }
            w.merge_inherited_unlocked(c, entry)
        })
    }

    /// The entry stays pending until the merge is whole: an entry read as settled before the
    /// class holds the merged set would be read without the inherited alternatives.
    pub(super) fn merge_inherited_unlocked(&mut self, c: ClassId, entry: SymId) -> Option<SymId> {
        self.merging.push(entry);
        let all = self.merged_alternatives(c, entry);
        self.merging.pop();
        let settled = self.settle_merged(c, entry, all);
        self.syms.sym_mut(entry).merge_pending = false;
        settled
    }

    /// The alternatives of `entry` in `c`, its own first, then the inherited methods that none
    /// of them overrides.
    pub(super) fn merged_alternatives(&mut self, c: ClassId, entry: SymId) -> (Vec<SymId>, Vec<SymId>) {
        let name = self.syms.sym(entry).name;
        let own: Vec<SymId> = match self.syms.alternatives(entry) {
            Some(alts) => alts.to_vec(),
            None => vec![entry],
        };
        let mut all = own.clone();
        let bases: Vec<(ClassId, TypeId)> = self.met_base_types(c);
        // A joined entry (`own` empty) takes a value of the name as an alternative next to the
        // methods, as a class of one's own does through `join_value_and_method`, and so does an
        // entry of methods: an inherited value their parameters do not match is overloaded by
        // them, as dotty's `membersNamed` keeps it (`def x(s: String)` beside an inherited `val x`).
        let values_too = own.is_empty() || own.iter().any(|&m| self.syms.sym(m).kind == SymKind::Def);
        for &(b, bt) in &bases[1..] {
            let mut k = 0;
            while let Some(p) = self.own_alternative(b, name, k) {
                k += 1;
                let kind = self.syms.sym(p).kind;
                if !(kind == SymKind::Def || (values_too && matches!(kind, SymKind::Val | SymKind::Var | SymKind::Given))) || self.is_private(p) {
                    continue;
                }
                let overridden = all.iter().any(|&m| self.same_parameters(c, &bases, m, p, bt) && self.same_target_name(m, p));
                if !overridden {
                    all.push(p);
                }
            }
        }
        (own, all)
    }

    /// Settles `entry` of `c` with the alternatives `merged_alternatives` found.
    pub(super) fn settle_merged(&mut self, c: ClassId, entry: SymId, (own, all): (Vec<SymId>, Vec<SymId>)) -> Option<SymId> {
        let name = self.syms.sym(entry).name;
        if all.len() == own.len() && !own.is_empty() {
            return Some(entry);
        }
        if all.len() <= 1 {
            self.syms.class_mut(c).members.remove(&name);
            return None;
        }
        let set = self.syms.new_overloaded(all[0], Owner::Class(c), all);
        self.syms.class_mut(c).members.insert(name, set);
        self.syms.note_member_name(c, name);
        self.syms.class_mut(c).has_overloads = true;
        // The entry it replaces stands for nothing any more.
        if let SymKind::Overloaded(_) = self.syms.sym(entry).kind {
            self.syms.sym_mut(entry).superseded = true;
        }
        // A set merged once the alternatives are named (a std class entered on demand): the
        // roots of its alternatives are told apart first, as the final pass tells them apart
        // before it names the sets.
        if self.alternatives_named && !self.naming_late_batch {
            self.suffix_clashing_roots(&[]);
            self.name_alternatives(set);
        }
        Some(set)
    }

    /// The members whose names a root suffixed after the final passes invalidated, named again
    /// before the reach pass reads them: a call marked by a stale plain name would keep the
    /// definitions above the one it runs, which a later build with the names settled leaves out.
    pub fn settle_dispatch_pending(&mut self) {
        if !self.alternatives_named {
            return;
        }
        for m in std::mem::take(&mut self.dispatch_pending) {
            self.dispatch_name(m);
        }
    }

    /// Whether `m` and `p`, members of `c` or of its ancestors, take the same parameters as `c`
    /// sees them, which makes the one that comes first override the other.
    pub(super) fn same_parameters(&mut self, c: ClassId, bases: &[(ClassId, TypeId)], m: SymId, p: SymId, p_owner: TypeId) -> bool {
        let m_owner = match self.syms.sym(m).owner {
            Owner::Class(mc) if mc != c => bases.iter().find(|&&(b, _)| b == mc).map(|&(_, t)| t),
            _ => None,
        };
        let msig = self.parameters_arc(m);
        let psig = self.parameters_arc(p);
        let psig = self.seen_from_enclosing_outer(c, p, psig);
        let p_owner = self.owner_seen_from_enclosing(c, p_owner);
        let lenient_using = self.is_std_scala_member(m) || self.is_std_scala_member(p);
        self.compare_sig_pair(c, msig, m_owner, psig, p_owner, true, lenient_using) != Agreement::Params
    }

    /// The signature of `p`, a member of a trait nested in a class, as the class `c` nested in
    /// classes sees it: the `this` of each class enclosing `p`'s is that of the nearest class
    /// enclosing `c` that derives from it or has it in its self type (`ExprPromises.this.Type[A]`
    /// of `ExprPromiseModule` in `ExprPromisesPlatform`'s object), since a parent's prefix is
    /// rooted there.
    fn seen_from_enclosing_outer(&mut self, c: ClassId, p: SymId, sig: Arc<MethodSig>) -> Arc<MethodSig> {
        let Owner::Class(b) = self.syms.sym(p).owner else { return sig };
        let enclosing = |t: &Self, k: ClassId| {
            let mut out = Vec::new();
            let mut at = t.syms.class(k).owner;
            // A local or anonymous class stands in the class whose body made it (chimney's
            // `new TotallyBuildIterable[M, A] { .. }` in a method of the cake).
            if at == Owner::Local {
                match t.anon_envs.get(&k) {
                    Some(env) => {
                        if let Some(h) = env.frames.iter().rev().find_map(|f| match f { super::Frame::Class(x) | super::Frame::Ctor(x) => Some(*x), _ => None }) {
                            at = Owner::Class(h);
                        }
                    }
                    None => t.env_of_peer_class(k),
                }
            }
            while let Owner::Class(o) = at {
                if t.syms.class(o).kind == ClassKind::Object || out.len() == 8 {
                    break;
                }
                out.push(o);
                at = t.syms.class(o).owner;
            }
            out
        };
        let outers = enclosing(self, c);
        if outers.is_empty() {
            return sig;
        }
        let mut sig = sig;
        for k in enclosing(self, b) {
            if outers.contains(&k) {
                break;
            }
            let Some(&e) = outers.iter().find(|&&e| self.syms.class(e).base_types.iter().any(|&(x, _)| x == k) || self.self_type_derives(e, k)) else { continue };
            let prefix = self.this_prefix(e);
            sig = self.sig_seen_from_outer(sig, prefix, k);
        }
        sig
    }

    /// The base type `owner_ty` of the local or nested class `c` with the `this` of each class it
    /// names seen from the class enclosing `c` that derives from it: a class extending an inner
    /// class (`new Parser[String] { .. }` in scala-parser-combinators' `RegexParsers`) has its
    /// parent's ancestors over the outer trait's `this` (`Parsers.this.Input`), whose members the
    /// enclosing class defines (`type Elem = Char`), as the parent's prefix (`RegexParsers.this`)
    /// gives them under dotty's `asSeenFrom`.
    fn owner_seen_from_enclosing(&mut self, c: ClassId, owner_ty: TypeId) -> TypeId {
        if !self.types.has_paths(owner_ty) {
            return owner_ty;
        }
        let mut t = owner_ty;
        for e in self.enclosing_classes(c) {
            let prefix = self.this_prefix(e);
            let bases: Vec<ClassId> = self.syms.class(e).base_types.iter().skip(1).map(|&(b, _)| b).collect();
            for k in bases {
                if self.mentions_this_of(t, k) {
                    t = self.as_seen_from(t, prefix, k);
                }
            }
        }
        t
    }

    /// The classes enclosing `c`, innermost first, up to an object: a local class's those of the
    /// body that made it.
    fn enclosing_classes(&self, k: ClassId) -> Vec<ClassId> {
        let mut out = Vec::new();
        let mut at = self.syms.class(k).owner;
        if at == Owner::Local {
            match self.anon_envs.get(&k) {
                Some(env) => {
                    if let Some(h) = env.frames.iter().rev().find_map(|f| match f { super::Frame::Class(x) | super::Frame::Ctor(x) => Some(*x), _ => None }) {
                        at = Owner::Class(h);
                    }
                }
                None => self.env_of_peer_class(k),
            }
        }
        while let Owner::Class(o) = at {
            if self.syms.class(o).kind == ClassKind::Object || out.len() == 8 {
                break;
            }
            out.push(o);
            at = self.syms.class(o).owner;
        }
        out
    }

    /// The signature of `s` for its parameters alone: while the result of `s` is being inferred
    /// they are known already, and that partial signature is read as a complete one is, in the
    /// reader's view with the overlays on (`partial_sig_hooked`: imported by a worker, exported
    /// into the base under the loader's lock).
    pub(super) fn parameters_of(&mut self, s: SymId) -> &MethodSig {
        if self.parameters_known(s) {
            if self.profile.sig_hook {
                return self.partial_sig_hooked(s);
            }
            return self.syms.sym(s).info.sig.as_deref().unwrap();
        }
        self.sig_of(s)
    }

    pub(super) fn parameters_arc(&mut self, s: SymId) -> Arc<MethodSig> {
        if self.parameters_known(s) {
            if self.profile.sig_hook {
                return self.partial_sig_hooked(s).clone();
            }
            return self.syms.sym(s).sig.clone().unwrap();
        }
        self.sig_arc(s)
    }

    fn parameters_known(&self, s: SymId) -> bool {
        let info = self.syms.sym(s);
        info.state() == Completion::InProgress && info.sig.is_some()
    }

    /// A library class that inherits one method name from two unrelated ancestors gets the
    /// entry joining their alternatives that a source class gets from
    /// `check_conflicting_members`: the name is overloaded in it, and the reach dispatches
    /// a call of either to the right one once they are named apart.
    pub(super) fn join_unrelated_inherited(&mut self, c: ClassId) {
        let bases: Vec<ClassId> = self.syms.class(c).base_types.iter().skip(1).map(|&(b, _)| b).collect();
        let extends = |t: &Self, sub: ClassId, sup: ClassId| t.syms.class(sub).base_types.iter().any(|&(x, _)| x == sup);
        let mut first_method: crate::intern::FxMap<Name, (ClassId, SymId)> = Default::default();
        let mut joined: Vec<SymId> = Vec::new();
        for &b in &bases {
            for m in self.syms.class(b).member_order.clone() {
                let info = self.syms.sym(m);
                if !matches!(info.kind, SymKind::Def | SymKind::Val | SymKind::Var) || info.mods & crate::ast::mods::PRIVATE != 0 || super::setters::is_concrete_setter(&self.syms, m) {
                    continue;
                }
                let name = info.name;
                match first_method.get(&name) {
                    None => {
                        first_method.insert(name, (b, m));
                    }
                    Some(&(first, like)) => {
                        let apart = first != b && !extends(self, first, b);
                        let is_def = |t: &Self, s: SymId| t.syms.sym(s).kind == SymKind::Def;
                        if apart && !self.syms.class(c).members.contains_key(&name) && !joined.contains(&like) && (is_def(self, m) || is_def(self, like)) {
                            joined.push(like);
                        }
                        // A method next to a value of its name from another trait (tapir's
                        // `Endpoint`: `def method(m)` with `lazy val method`) cannot keep the
                        // plain name in the output, which the value's property takes.
                        if apart && is_def(self, m) != is_def(self, like) {
                            let method = if is_def(self, m) { m } else { like };
                            self.suffixed_roots.insert(method, ());
                            // Named plain before this join (another completion's naming, on any
                            // worker), it is named again, as the final pass names a root it suffixes:
                            // the name is the join's whichever completion ran first.
                            if self.syms.sym(method).dispatch == Dispatch::PLAIN {
                                self.syms.sym_mut(method).dispatch = Dispatch::UNKNOWN;
                            }
                        }
                    }
                }
            }
        }
        for like in joined {
            self.add_joined_entry(c, like);
        }
    }

    /// A placeholder entry in `c` for a name that two unrelated ancestors define: the first
    /// lookup collects their alternatives.
    pub(super) fn add_joined_entry(&mut self, c: ClassId, like: SymId) {
        let name = self.syms.sym(like).name;
        let set = self.syms.new_overloaded(like, Owner::Class(c), Vec::new());
        let mut info = self.syms.sym_mut(set);
        info.meets_inherited = true;
        info.merge_pending = true;
        self.syms.class_mut(c).members.insert(name, set);
        self.syms.note_member_name(c, name);
    }

    // ---- names in the output ----

    /// The name of the method `m` in the output when it is not its Scala name: an alternative
    /// of an overloaded name carries its erased parameter types. The name is that of the
    /// declaration `m` overrides, if any, so that a call through an ancestor reaches it; a
    /// method that was the only one of its name where it was first declared keeps the plain
    /// name all the way down. Members of JS types keep their names: there the alternatives
    /// are the ways to call one JavaScript method.
    /// The name `m` goes by in the output.
    pub fn output_name_of(&mut self, m: SymId) -> Name {
        self.dispatch_name(m).unwrap_or(self.syms.sym(m).name)
    }

    pub(super) fn dispatch_name(&mut self, m: SymId) -> Option<Name> {
        let settled = self.syms.sym(m).dispatch;
        if settled != Dispatch::UNKNOWN {
            // Its name where it has one of its own; none where it keeps its own or is being named.
            return settled.name();
        }
        let (name, owner, overloadable, value_alternative) = {
            let info = self.syms.sym(m);
            (info.name, info.owner, info.kind == SymKind::Def && !info.is_extension, info.kind == SymKind::Val && info.alternative)
        };
        if !(overloadable || value_alternative) || self.nameless_inline(m) {
            self.syms.sym_mut(m).dispatch = Dispatch::PLAIN;
            return None;
        }
        self.syms.sym_mut(m).dispatch = Dispatch::IN_PROGRESS;
        let named = match owner {
            Owner::Local => None,
            _ if self.target_name(m).is_some() && self.overrides_nothing(m) => self.target_name(m),
            // A value beside another of its name goes by its target name, one without by its own.
            _ if value_alternative => None,
            Owner::Package(p) => {
                let entry = self.syms.package_object_entry(p, name).and_then(|e| e.term);
                let overloaded = entry.map_or(false, |e| self.syms.alternatives(e).is_some());
                overloaded.then(|| self.suffixed_name(m, entry.unwrap()))
            }
            Owner::Class(c) if self.syms.class(c).js != JsKind::Scala => None,
            // The runtime calls `toString`, `hashCode` and `equals` by their plain names.
            Owner::Class(_) if matches!(name, names::TO_STRING | names::HASH_CODE | names::EQUALS) && self.matches_any_member(m) => None,
            // So do its product functions `Product`'s and `Equals`' members the rule gives, which
            // an implementation or its bridge answers under that name (dotty's `matchingMember`
            // at the class site: `productElement(i: A)` of a `Supply[Int]`).
            Owner::Class(_)
                if matches!(name, names::PRODUCT_ARITY | names::PRODUCT_ELEMENT | names::PRODUCT_PREFIX | names::PRODUCT_ELEMENT_NAME | names::CAN_EQUAL_METHOD)
                    && self.matches_product_member(m) =>
            {
                None
            }
            Owner::Class(c) => {
                self.complete_class(c);
                // Another parameter list than `Any`'s member of the name is an alternative of it
                // (dotty's `matchingMember` keeps both), in a program's class or one read from
                // the products, with the same name in either; teq's own std keeps its names.
                let beside_any = matches!(name, names::TO_STRING | names::HASH_CODE | names::EQUALS) && !self.std_source(self.syms.class(c).file);
                match self.overridden_dispatch(c, m) {
                    Some(inherited) => inherited,
                    None => (beside_any || !self.keeps_plain_name(m)).then(|| {
                        let entry = self.settled_entry(c, name).unwrap_or(m);
                        self.suffixed_name(m, entry)
                    }),
                }
            }
        };
        self.syms.sym_mut(m).dispatch = named.map_or(Dispatch::PLAIN, Dispatch::named);
        named
    }

    /// `@targetName("name")` on an alternative of an overloaded name: the name erasure and the
    /// output know it by, which is how two alternatives that erase alike are told apart.
    fn target_name(&mut self, m: SymId) -> Option<Name> {
        if !self.syms.sym(m).alternative {
            return None;
        }
        self.target_name_of(m)
    }

    /// The `@targetName` `m` declares, from a jar's signature or a source's annotation, whether or
    /// not it is an alternative here: what tells two methods of one name and one erasure apart
    /// where neither overrides the other, as the interpreter's walk for an override needs
    /// (`Interp::alternative_member`), and the name the JVM's class files give an alternative
    /// (`source_target_names`).
    ///
    /// A source's annotation is `scala.annotation.targetName` by its class, as its type resolves
    /// where `m` is defined (the route a written type takes, the class path's included), under
    /// whatever name the scope gives it (`import scala.annotation.{targetName as tn}`, `import
    /// scala.annotation.*`, `@scala.annotation.targetName`), and not a class of the program that
    /// takes the name.
    pub(crate) fn target_name_of(&mut self, m: SymId) -> Option<Name> {
        self.target_name_among(m, None)
    }

    /// `target_name_of`, resolving only the annotations written under one of `only`'s names.
    fn target_name_among(&mut self, m: SymId, only: Option<&[Name]>) -> Option<Name> {
        // An export's forwarder carries its member's annotations (`Namer.addForwarder`): another
        // module's member compiled by teq has its `@targetName` among the products' names, which
        // its class files name it by (`jvm::gen::target_name`).
        if let Some(fwd) = self.syms.forward_of(m) {
            let target = fwd.target;
            if self.loaded.as_ref().map_or(false, |l| l.syms.contains_key(&target)) {
                self.sig_of(target);
                if let Some(n) = self.loaded.as_ref().and_then(|l| l.product_target_names.get(&target).copied()) {
                    return Some(n);
                }
            }
            return self.target_name_of(target);
        }
        if self.loaded.as_ref().map_or(false, |l| l.syms.contains_key(&m)) {
            self.sig_of(m);
            return self.loaded.as_ref().unwrap().target_names.get(&m).copied();
        }
        let info = self.syms.sym(m);
        let (file, owner, at) = (info.file, info.owner, info.span.start);
        let ast = self.ast(file);
        // The annotation takes one string, the name: the others are not resolved.
        let written: Vec<(crate::ast::TyExprId, crate::ast::StrId)> = ast
            .def(info.def?)
            .annots
            .iter()
            .filter(|a| only.map_or(true, |names| names.contains(&a.name)))
            .filter_map(|a| Some((ast.annot_new(a)?.0, *ast.annot_args(a).first()?)))
            .collect();
        if written.is_empty() {
            return None;
        }
        let env = self.env_at(file, owner, at);
        let text = self.with_env(env, |t| {
            let mark = t.diags.items.len();
            let found = written.iter().find(|&&(ty, _)| {
                let resolved = t.resolve_type_ctor(ty);
                matches!(t.types.get(resolved), Type::Class(k, _) | Type::Ctor(k) if t.is_target_name_class(k))
            });
            t.drop_reported_since(mark);
            found.map(|&(_, arg)| ast.str(arg).to_string())
        })?;
        Some(self.interner.intern(&text))
    }

    /// Whether `k` is `scala.annotation.targetName`, the lean std's or the class path's, by its
    /// qualified name: what an annotation's type resolved to is compared, so the class is never
    /// looked up apart from the annotation's own resolution.
    fn is_target_name_class(&self, k: ClassId) -> bool {
        self.is_scala_annotation_class(k, "targetName")
    }

    /// Whether `k` is the class `name` of the package `scala.annotation`, by its qualified name.
    pub(super) fn is_scala_annotation_class(&self, k: ClassId, name: &str) -> bool {
        let info = self.syms.class(k);
        let Owner::Package(p) = info.owner else { return false };
        let named = |p: PkgId, n: &str| self.interner.get(self.syms.pkg(p).name) == n;
        self.interner.get(info.name) == name
            && named(p, "annotation")
            && self.syms.pkg(p).parent.map_or(false, |q| named(q, "scala") && self.syms.pkg(q).parent.map_or(true, |r| r == ROOT_PKG))
    }

    /// The `@targetName`s of the program's and the std's defs, resolved as `target_name_of`
    /// resolves them: the names the JVM's class files give those methods, every one of them as
    /// under scalac, overloaded or not (`jvm::Input::source_target_names`).
    ///
    /// An alternative's annotations are resolved as `target_name_of` resolves them; another def's
    /// only where written `targetName` or under a name its file's imports give `targetName`
    /// (`import scala.annotation.{targetName as tn}`): the std's thousands of `@js` and `@jvm`
    /// stay unresolved. A resolution may enter the annotation's class (a written-out
    /// `@scala.annotation.targetName`'s, from the class path), so a JVM build makes the map before
    /// its reach is walked or a kept one compared, whose tables then cover the class (`main.rs`,
    /// `watch.rs`'s `jvm_target_names`).
    pub(crate) fn source_target_names(&mut self) -> FxMap<SymId, Name> {
        let mut out = FxMap::default();
        let target_name = self.interner.intern("targetName");
        let mut written_names: FxMap<FileId, Vec<Name>> = FxMap::default();
        for i in 0..self.syms.syms.len() {
            let s = SymId(i as u32);
            let info = self.syms.sym(s);
            // A value beside another of its name goes by its target name too: its field, its
            // getter and a trait's setter (`T$_setter_$cols$minusInt_$eq`), as scalac names them.
            if info.kind != SymKind::Def && !(info.kind == SymKind::Val && info.alternative) {
                continue;
            }
            let (file, alternative) = (info.file, info.alternative || info.meets_inherited);
            if info.def.is_none() && info.mods & crate::ast::mods::FINAL != 0 && self.syms.is_forwarder(s) {
                if let Some(n) = self.target_name_of(s) {
                    out.insert(s, n);
                }
                continue;
            }
            let Some(d) = info.def else { continue };
            let ast = self.ast(file);
            if ast.def(d).annots.is_empty() || self.loaded.as_ref().map_or(false, |l| l.syms.contains_key(&s)) {
                continue;
            }
            let found = if alternative {
                self.target_name_of(s)
            } else {
                let names = written_names.entry(file).or_insert_with(|| {
                    let mut names = vec![target_name];
                    for import in ast.imports.iter().chain(&ast.local_imports) {
                        if let crate::ast::ImportSel::Name(n, Some(alias)) = import.sel {
                            if n == target_name && !names.contains(&alias) {
                                names.push(alias);
                            }
                        }
                    }
                    names
                });
                if !ast.def(d).annots.iter().any(|a| names.contains(&a.name)) {
                    continue;
                }
                let names = names.clone();
                self.target_name_among(s, Some(&names))
            };
            if let Some(n) = found {
                out.insert(s, n);
            }
        }
        // An inline accessor of an expanded name, `INLINEACCESSOR(EXPANDED(p$C, x))`
        // (`typer::accessors`), is `p$C$$inline$x` in the class file, the qualifier mangled
        // first, as scalac's backend mangles `PrepareInlineable.accessorNameOf`'s name.
        let accessors: Vec<((ClassId, SymId, bool), SymId)> = self.inline_accessor_syms.iter().map(|(&k, &s)| (k, s)).collect();
        for ((c, target, setter), s) in accessors {
            let (prefix, member) = self.inline_accessor_parts(c, target, setter);
            if !prefix.is_empty() {
                let binary = self.interner.intern(&format!("{}$$inline${}", prefix.join("$"), crate::jvm::names::encode(&member)));
                out.insert(s, binary);
            }
        }
        (self.jvm_volatile, self.jvm_thread_unsafe, self.jvm_thrown_types) = self.source_marks();
        out
    }

    /// The vals, vars and class parameters of the program's and the std's sources that
    /// `@scala.volatile` marks (`Worker::jvm_volatile`, `ACC_VOLATILE` on their fields), and their
    /// lazy members that `@scala.annotation.threadUnsafe` marks (`Worker::jvm_thread_unsafe`: dotty's
    /// `SymUtils.isThreadUnsafe`, which `LazyVals.transformLazyVal` asks of a field, never of a
    /// local), and the types the methods throw (`@scala.throws`, Definitions.scala 1096), each resolved
    /// as `target_name_of` resolves `@targetName`: by the class its type resolves to, dealiased,
    /// where the definition stands, whatever a program writes (an alias, a renaming import), not a
    /// class of the program that takes the name. Only the marks' names and their import aliases are read in the std.
    /// With `source_target_names`, before the reach, as a resolution may enter the annotation's
    /// class.
    fn source_marks(&mut self) -> (FxMap<SymId, ()>, FxMap<SymId, ()>, FxMap<SymId, Vec<TypeId>>) {
        let mut volatile_marks = FxMap::default();
        let mut unsafe_marks = FxMap::default();
        let mut thrown_types = FxMap::default();
        let throws = self.interner.lookup("throws");
        let volatile = self.interner.lookup("volatile");
        let thread_unsafe = self.interner.lookup("threadUnsafe");
        if volatile.is_none() && thread_unsafe.is_none() && throws.is_none() {
            return (volatile_marks, unsafe_marks, thrown_types);
        }
        let mut written_names: FxMap<FileId, Vec<Name>> = FxMap::default();
        for i in 0..self.syms.syms.len() {
            let s = SymId(i as u32);
            let info = self.syms.sym(s);
            // A given alias without parameters is a lazy val to dotty (`Parsers.givenDef`: `mods1 |= Lazy` and a
            // `ValDef`; with parameters a def, inline no field), so `LazyVals.transformLazyVal` asks it for
            // `isThreadUnsafe` as it asks a lazy val.
            let given_alias = info.kind == SymKind::Given
                && info.impl_class.is_none()
                && info.mods & crate::ast::mods::INLINE == 0
                && info.sig.as_ref().map_or(true, |sig| sig.tparams.is_empty() && sig.clauses.is_empty());
            let field = matches!(info.kind, SymKind::Val | SymKind::Var);
            let method = info.def.is_some() && matches!(info.kind, SymKind::Def | SymKind::Given);
            if !(field || given_alias || method) || self.loaded.as_ref().map_or(false, |l| l.syms.contains_key(&s)) {
                continue;
            }
            let (file, owner, at, name) = (info.file, info.owner, info.span.start, info.name);
            let lazy_member = owner != Owner::Local && ((info.kind == SymKind::Val && info.mods & crate::ast::mods::LAZY != 0) || given_alias);
            let ast = self.ast(file);
            // A definition's own annotations, or a class parameter's, its class's clause's.
            let mut annots: Vec<crate::ast::Annot> = match (info.def, owner) {
                (Some(d), _) => ast.def(d).annots.clone(),
                (None, Owner::Class(c)) => {
                    let Some(cd) = self.syms.class(c).def.filter(|_| self.syms.class(c).file == file) else { continue };
                    let crate::ast::DefKind::Class(cls) = &ast.def(cd).kind else { continue };
                    let Some(p) = cls.clauses.iter().flat_map(|cl| cl.params.iter()).find(|p| p.name == name) else { continue };
                    ast.param_annots(p).to_vec()
                }
                _ => continue,
            };
            if annots.is_empty() {
                continue;
            }
            let names = written_names.entry(file).or_insert_with(|| {
                let mut names: Vec<Name> = volatile.into_iter().chain(thread_unsafe).chain(throws).collect();
                for import in ast.imports.iter().chain(&ast.local_imports) {
                    if let crate::ast::ImportSel::Name(n, Some(alias)) = import.sel {
                        if (Some(n) == volatile || Some(n) == thread_unsafe || Some(n) == throws) && !names.contains(&alias) {
                            names.push(alias);
                        }
                    }
                }
                names
            });
            // A program's annotation is resolved whatever its spelling (`type V = scala.volatile`);
            // the std's, only under one of the names of the marks.
            let program = self.is_program_file(file);
            if !program {
                annots.retain(|a| names.contains(&a.name));
            }
            if annots.is_empty() {
                continue;
            }
            let env = self.env_at(file, owner, at);
            let (is_volatile, is_unsafe, exceptions) = self.with_env(env, |t| {
                let mark = t.diags.items.len();
                let mut found = (false, false, Vec::new());
                for a in &annots {
                    if method {
                        found.2.extend(t.thrown_type(file, a.instance));
                    }
                    if field || lazy_member {
                        let Some((ty, _)) = ast.annot_new(a) else { continue };
                        let resolved = t.resolve_type_ctor(ty);
                        let resolved = t.dealias(resolved);
                        if let Type::Class(k, _) | Type::Ctor(k) = t.types.get(resolved) {
                            found.0 |= field && t.is_scala_class(k, "volatile");
                            found.1 |= lazy_member && t.is_scala_annotation_class(k, "threadUnsafe");
                        }
                    }
                    if !method && (found.0 || !field) && (found.1 || !lazy_member) {
                        break;
                    }
                }
                t.drop_reported_since(mark);
                found
            });
            if is_volatile {
                volatile_marks.insert(s, ());
            }
            if is_unsafe {
                unsafe_marks.insert(s, ());
            }
            if !exceptions.is_empty() {
                thrown_types.insert(s, exceptions);
            }
        }
        (volatile_marks, unsafe_marks, thrown_types)
    }

    fn overrides_nothing(&mut self, m: SymId) -> bool {
        let mut roots = Vec::new();
        self.root_declarations(m, 0, &mut roots);
        roots == [m]
    }

    /// `m` implements `root` and nothing else, so it goes by its name in the output: the method
    /// of the class that a lambda for a trait with one abstract method becomes.
    pub(super) fn name_like(&mut self, m: SymId, root: SymId) {
        let info = self.syms.sym(root);
        if !(info.alternative || info.meets_inherited || info.dispatch.is_named()) {
            return;
        }
        let root = self.std_rooted_beside(m, root).unwrap_or(root);
        self.name_like_always(m, root)
    }

    /// The member `m` implements beside `root` whose root the std declares, where `root`'s own is
    /// none of the std's: `m` goes by that member's name, as a class's own method does
    /// (`overridden_dispatch`), and its class answers `root`'s name through a bridge (`bridges_of`).
    fn std_rooted_beside(&mut self, m: SymId, root: SymId) -> Option<SymId> {
        if self.std_rooted(root) {
            return None;
        }
        let Owner::Class(c) = self.syms.sym(m).owner else { return None };
        let name = self.syms.sym(m).name;
        let bases: Vec<(ClassId, TypeId)> = self.met_base_types(c);
        for &(b, bt) in bases.iter().skip(1) {
            let mut k = 0;
            while let Some(p) = self.own_alternative(b, name, k) {
                k += 1;
                if p == root || self.syms.sym(p).kind != SymKind::Def || self.is_private(p) {
                    continue;
                }
                if self.same_parameters(c, &bases, m, p, bt) && self.std_rooted(p) {
                    return Some(p);
                }
            }
        }
        None
    }

    pub(super) fn name_beside_method(&mut self, m: SymId) {
        let n = self.suffixed_name(m, m);
        self.publish_dispatch_name(m, n);
    }

    pub(super) fn name_like_always(&mut self, m: SymId, root: SymId) {
        if !self.alternatives_named {
            self.named_like.push((m, root));
            return;
        }
        if let Some(n) = self.dispatch_name(root) {
            self.publish_dispatch_name(m, n);
        }
    }

    /// Gives `m` the name `n` in the output, a state of its record: under the loader's lock where
    /// `m` is a record of the shared region (`shared_write`); the name is computed before,
    /// outside it.
    fn publish_dispatch_name(&mut self, m: SymId, n: Name) {
        self.shared_write(m, |w| {
            w.syms.sym_mut(m).dispatch = Dispatch::named(n);
        });
    }

    /// The callee for the alternative that was chosen when it is no method: a val among the
    /// alternatives of a name that an ancestor overloads.
    fn value_alternative(&mut self, recv: Option<TExprId>, recv_ty: Option<TypeId>, sym: SymId) -> Option<Callee> {
        if self.syms.sym(sym).kind == SymKind::Def {
            return None;
        }
        let (recv, recv_ty) = (recv?, recv_ty?);
        let owner_ty = match self.syms.sym(sym).owner {
            Owner::Class(oc) => self.base_type(recv_ty, oc),
            _ => None,
        };
        Some(self.member_callee_in(recv, recv_ty, owner_ty, sym))
    }

    /// Whether the method `m` of a class, which overrides nothing, is the only one of its name
    /// there and in every class that inherits it next to a method it does not override.
    fn is_function_apply(&self, m: SymId) -> bool {
        let info = self.syms.sym(m);
        matches!(info.owner, Owner::Class(c) if info.name == names::APPLY && self.is_function_class(c))
    }

    fn keeps_plain_name(&mut self, m: SymId) -> bool {
        if self.suffixed_roots.contains_key(&m) {
            return false;
        }
        // What the class's alternatives say does not change while the roots are suffixed: read
        // once per member.
        if let Some(plain) = self.plain_name_members.get(m) {
            return plain;
        }
        let plain = self.alternatives_leave_plain_name(m);
        self.plain_name_members.set(m, plain);
        plain
    }

    /// Whether the alternatives of `m`'s name in its class, but `m` itself, are none that is
    /// written out: a nameless inline method, a concrete var's setter or a pickle's synthesized
    /// case `apply`, which the constructor stands for, is not.
    fn alternatives_leave_plain_name(&mut self, m: SymId) -> bool {
        let (name, Owner::Class(c)) = (self.syms.sym(m).name, self.syms.sym(m).owner) else { return true };
        let Some(entry) = self.settled_entry(c, name) else { return true };
        // A concrete var's setter has no output, its call being the var's assignment. The
        // alternatives are read by index, with no copy of them made for every member named.
        let n = self.syms.alternatives(entry).map_or(0, |a| a.len());
        let mut written = 0;
        for i in 0..n {
            let a = self.syms.alternatives(entry).map_or(m, |alts| alts[i]);
            if a == m || (!self.nameless_inline(a) && !super::setters::is_concrete_setter(&self.syms, a) && !self.is_synthesized_case_apply(a)) {
                written += 1;
            }
        }
        written <= 1
    }

    /// An inline method that overrides nothing is expanded where it is called and is no
    /// member of the output: it has no name there and takes none from the alternatives beside
    /// it. One that overrides a method keeps a body for the calls through what it overrides.
    pub(super) fn nameless_inline(&mut self, m: SymId) -> bool {
        self.syms.sym(m).mods & crate::ast::mods::INLINE != 0 && self.overrides_nothing(m)
    }

    /// `root_declarations` of `m` alone, which the class hierarchy settles once `m`'s class is
    /// complete, and which every set merged after the final passes asks again.
    fn roots_of(&mut self, m: SymId) -> Arc<[SymId]> {
        if let Some(r) = self.roots_memo.get(&m) {
            return r.clone();
        }
        let mut out = Vec::new();
        self.root_declarations(m, 0, &mut out);
        let r: Arc<[SymId]> = out.into();
        self.roots_memo.insert(m, r.clone());
        r
    }

    /// The declarations that `m` overrides and that override nothing themselves; `m` itself
    /// when it overrides nothing.
    pub(super) fn root_declarations(&mut self, m: SymId, depth: u32, out: &mut Vec<SymId>) {
        let (name, owner) = (self.syms.sym(m).name, self.syms.sym(m).owner);
        let mut overrides = false;
        if let (Owner::Class(c), true) = (owner, depth < 64) {
            self.complete_class(c);
            let bases: Vec<(ClassId, TypeId)> = self.met_base_types(c);
            for &(b, bt) in bases.iter().skip(1) {
                let mut k = 0;
                while let Some(p) = self.own_alternative(b, name, k) {
                    k += 1;
                    if self.syms.sym(p).kind == SymKind::Def && !self.is_private(p) && self.same_parameters(c, &bases, m, p, bt) {
                        overrides = true;
                        self.root_declarations(p, depth + 1, out);
                    }
                }
            }
        }
        if !overrides && !out.contains(&m) {
            out.push(m);
        }
    }

    /// Two methods of one name that a class inherits from unrelated ancestors, neither of which
    /// overloads the name, would both be called by that name in the output; so would a method
    /// that overrides an alternative of an overloaded name in one ancestor and the only method
    /// of that name in another. The declarations at the root of such methods get suffixed names
    /// like the alternatives of an overloaded name. Which roots that concerns depends on the
    /// classes of the program, not on its method bodies.
    fn suffix_clashing_roots(&mut self, members: &[SymId]) {
        self.roots_told = self.syms.overloads.len();
        // The classes are settled here: what a name asked earlier was told is asked again.
        self.plain_name_members.clear();
        // The roots of the alternatives of one class, of which one at most can keep the plain
        // name, and the roots of one method, which have to agree on its name; each with whether
        // the class is the std's own, a class's with the number of its alternatives, whose groups stand
        // before it, and an alternative's with the alternative as the class has it and whether the class
        // declares it.
        let mut groups: Vec<(bool, bool, Vec<SymId>, usize, Option<(SymId, bool)>)> = Vec::new();
        for i in 0..self.syms.overloads.len() {
            let (set, alts) = (self.syms.overloads[i].0, self.syms.overloads[i].1.clone());
            let Owner::Class(c) = self.syms.sym(set).owner else { continue };
            if self.syms.sym(set).superseded {
                continue;
            }
            if self.syms.class(c).js != JsKind::Scala || (self.in_jar(self.syms.class(c).file) && self.syms.class(c).owner != Owner::Local) {
                continue;
            }
            // In a class of a library body a function class's `apply`, which the runtime calls a
            // function value by, keeps its plain name: scalac let the class have it.
            let body_local = self.syms.class(c).owner == Owner::Local && self.in_jar(self.syms.class(c).file);
            let of_std = self.std_source(self.syms.class(c).file);
            let mut roots = Vec::new();
            for &a in &alts {
                let mut own = self.roots_of(a).to_vec();
                if body_local {
                    own.retain(|&r| !self.is_function_apply(r));
                }
                for &r in own.iter() {
                    if !roots.contains(&r) {
                        roots.push(r);
                    }
                }
                groups.push((true, of_std, own, 0, Some((a, self.syms.sym(a).owner == Owner::Class(c)))));
            }
            groups.push((false, of_std, roots, alts.len(), None));
        }
        for &m in members {
            let mut roots = Vec::new();
            self.root_declarations(m, 0, &mut roots);
            groups.push((true, self.std_declared(m), roots, 0, None));
        }
        // A root that gets a suffix may share a group with another plain one: until nothing changes.
        for _ in 0..16 {
            let mut changed = false;
            for g in 0..groups.len() {
                let (one_method, of_std, roots, alternatives) = (&groups[g].0, &groups[g].1, &groups[g].2, groups[g].3);
                let plain: Vec<SymId> = roots.iter().copied().filter(|&r| self.keeps_plain_name(r)).collect();
                let clash = match one_method {
                    true => !plain.is_empty() && plain.len() < roots.len(),
                    false => plain.len() > 1,
                };
                if clash {
                    // A value among the roots keeps its plain name whatever the group does (`dispatch_name`):
                    // beside it no other root can stay plain, the std's neither.
                    let beside_value = roots.iter().any(|&r| matches!(self.syms.sym(r).kind, SymKind::Val | SymKind::Var));
                    // Two roots of the std's that one class holds as two methods cannot both keep the name
                    // there: they take the suffix with the group, but a function class's `apply`, which the
                    // runtime calls a function value by.
                    let std_plain = plain.iter().filter(|&&r| self.std_declared(r)).count();
                    let two_of_std = !*one_method && std_plain > 1;
                    for r in plain {
                        // A root the std declares keeps the name the std's own classes give it, whatever a
                        // program's or a library's class joins it with another method: the runtime and the
                        // std's code reach it by that name in every program. The group's other roots take the
                        // suffix, and a method that overrides roots of two names answers under both
                        // (`overridden_dispatch`, `bridges_of`).
                        if !of_std
                            && !beside_value
                            && self.std_declared(r)
                            && (!two_of_std || self.is_function_apply(r))
                            && !self.erases_like_another(&groups[g - alternatives..g], r)
                            && !self.two_inherited_bodies(&groups[g - alternatives..g], r)
                        {
                            continue;
                        }
                        self.suffixed_roots.insert(r, ());
                        if self.alternatives_named {
                            self.renamed_roots.push(r);
                        }
                        // A root named plain before its set was merged is named again.
                        if self.syms.sym(r).dispatch == Dispatch::PLAIN {
                            self.syms.sym_mut(r).dispatch = Dispatch::UNKNOWN;
                        }
                        changed = true;
                    }
                }
            }
            if !changed {
                break;
            }
        }
        // What overrides such a root takes its name.
        let mut roots: Vec<SymId> = self.suffixed_roots.iter().map(|(&s, _)| s).collect();
        roots.sort_unstable();
        let owners: Vec<ClassId> = roots.iter().filter_map(|&r| match self.syms.sym(r).owner {
            Owner::Class(rc) => Some(rc),
            _ => None,
        }).collect();
        if self.subclasses.unindexed.is_empty() {
            self.subclasses.unindexed = [self.b.product, self.b.equals, self.b.reflect_enum, self.java_serializable.flatten()].into_iter().flatten().collect();
        }
        let below = self.subclasses.below(&self.syms, &owners);
        for root in roots {
            let (name, Owner::Class(rc)) = (self.syms.sym(root).name, self.syms.sym(root).owner) else { continue };
            for &d in &below[&rc] {
                let mut k = 0;
                while let Some(m) = self.own_alternative(d, name, k) {
                    k += 1;
                    if self.syms.sym(m).dispatch == Dispatch::PLAIN {
                        self.syms.sym_mut(m).dispatch = Dispatch::UNKNOWN;
                    }
                    if !self.dispatch_pending.contains(&m) {
                        self.dispatch_pending.push(m);
                    }
                    // Its method may implement a root of another name beside this one: the class's
                    // bridges are looked for (`bridges_of`).
                    if !self.syms.class(d).has_overloads {
                        self.syms.class_mut(d).has_overloads = true;
                    }
                }
            }
        }
    }

    /// The output name of what `m` overrides in the ancestors of `c`: `None` when it overrides
    /// nothing.
    fn overridden_dispatch(&mut self, c: ClassId, m: SymId) -> Option<Option<Name>> {
        let name = self.syms.sym(m).name;
        let bases: Vec<(ClassId, TypeId)> = self.met_base_types(c);
        // A class under an `@objectFunction` trait is called as a function by the calling convention
        // (`Emitter::emit_function_call`), which calls its `apply` as it is named: what a function
        // type's members are called in the output is no name of its.
        let object_function = bases.iter().any(|&(b, _)| self.syms.class(b).object_function);
        let mut inherited: Option<Option<Name>> = None;
        // The overridden member `inherited` is the name of, with the ancestor's type it comes from.
        let mut named_by: Option<SymId> = None;
        let mut named_at: TypeId = ANY;
        for &(b, bt) in &bases[1..] {
            if object_function && (self.is_function_class(b) || self.is_partial_function(b)) {
                continue;
            }
            let mut k = 0;
            while let Some(p) = self.own_alternative(b, name, k) {
                k += 1;
                if self.syms.sym(p).kind != SymKind::Def || self.is_private(p) || !self.same_parameters(c, &bases, m, p, bt) {
                    continue;
                }
                let theirs = self.dispatch_name(p);
                // Whether, of two overridden members of two names, a root of one is the std's declaration:
                // which of the two it is, `p` (true) or the one met before.
                let std_named = |t: &mut Self, before: Option<SymId>| match (t.std_rooted(p), before.is_some_and(|q| t.std_rooted(q))) {
                    (false, false) => None,
                    (theirs, ours) => Some(theirs && !ours),
                };
                match inherited {
                    None => (inherited, named_by, named_at) = (Some(theirs), Some(p), bt),
                    // Beside a member whose root the std declares, the method takes the std's name, which the
                    // runtime calls it by; its class answers the other name through a bridge (`bridges_of`).
                    Some(ours) if ours != theirs && std_named(self, named_by).is_some() => {
                        if std_named(self, named_by) == Some(true) {
                            (inherited, named_by, named_at) = (Some(theirs), Some(p), bt);
                        }
                    }
                    Some(ours) if ours != theirs && self.is_library_class(c) => {
                        self.note_name_clash(c, name);
                    }
                    // A class of a jar's body runs only in the interpreter in link mode, which
                    // calls by signature: the names are those of an output not written.
                    Some(ours) if ours != theirs && (self.link_mode() || self.interp) && self.is_body_file(self.syms.class(c).file) => {
                        self.note_name_clash(c, name);
                    }
                    // A method of a written class that the override check refuses has that record, the
                    // one scalac has of it. A class an expansion made is told nothing by the check
                    // (`check_copy_overrides`) and keeps this one.
                    Some(ours) if ours != theirs && self.syms.class(c).made_at.is_none() && self.override_refused(c, m, &[(named_by.unwrap_or(p), named_at), (p, bt)]) => {}
                    Some(ours) if ours != theirs => {
                        let msg = format!(
                            "{} in {} overrides methods that are called {} and {} in the JavaScript output, since only one of the ancestors overloads it; declare the alternatives in one trait",
                            self.name_str(name),
                            self.class_description(c),
                            self.name_str(ours.unwrap_or(name)),
                            self.name_str(theirs.unwrap_or(name)),
                        );
                        let (file, span) = (self.syms.sym(m).file, self.syms.sym(m).span);
                        self.diags.error_by(crate::source::Group::Own, file, span, msg);
                    }
                    Some(_) => {}
                }
            }
        }
        inherited
    }

    /// Whether the alternative of a class that `r` is a root of (`alternatives`: each with its roots) erases
    /// like another of them that no `@targetName` tells from it: by the alternative as the class has it or by
    /// one of its roots, whose erasure a bridge takes, on either side. scalac refuses the class that holds
    /// the two (a name clash after erasure), and the suffixes, which give the two one name, refuse it here:
    /// the std's root is then suffixed with the rest.
    fn erases_like_another(&mut self, alternatives: &[(bool, bool, Vec<SymId>, usize, Option<(SymId, bool)>)], r: SymId) -> bool {
        if self.target_name_of(r).is_some() {
            return false;
        }
        let mut own: Vec<SymId> = Vec::new();
        for (_, _, roots, _, alternative) in alternatives.iter().filter(|g| g.2.contains(&r)) {
            for m in roots.iter().copied().chain(alternative.map(|(a, _)| a)) {
                if !own.contains(&m) {
                    own.push(m);
                }
            }
        }
        for (_, _, roots, _, alternative) in alternatives {
            if roots.contains(&r) {
                continue;
            }
            for o in roots.iter().copied().chain(alternative.map(|(a, _)| a)) {
                if self.target_name_of(o).is_some() {
                    continue;
                }
                for i in 0..own.len() {
                    if self.erase_alike(own[i], o) {
                        return true;
                    }
                }
            }
        }
        false
    }

    /// On the JVM, whether the class takes the alternative of `r` and another of them from its parents,
    /// each with a body: the class file's forwarders for two such methods of one name are not told apart
    /// there, so the std's root is suffixed with the rest and the class is named as two such are.
    fn two_inherited_bodies(&mut self, alternatives: &[(bool, bool, Vec<SymId>, usize, Option<(SymId, bool)>)], r: SymId) -> bool {
        if !self.jvm {
            return false;
        }
        let (mut of_root, mut of_another) = (false, false);
        for (_, _, roots, _, alternative) in alternatives {
            let Some((a, declared)) = *alternative else { continue };
            if declared || self.is_abstract_member(a) {
                continue;
            }
            match roots.contains(&r) {
                true => of_root = true,
                false => of_another = true,
            }
        }
        of_root && of_another
    }

    /// Whether the methods `a` and `b` erase to the same parameters and result as scalac computes them
    /// (`pickled_signature`: a value class is what it wraps), which is what its check of clashes after
    /// erasure compares; their type parameters are gone by then and are no part of it.
    /// Where teq's types do not tell the signature of one of them the two count as alike, and the
    /// std's root takes the suffix with the rest.
    fn erase_alike(&mut self, a: SymId, b: SymId) -> bool {
        use super::loader::declared::PickledSigParam;
        let shown = |(params, result): (Vec<PickledSigParam>, String)| {
            let params: Vec<String> = params
                .into_iter()
                .filter_map(|p| match p {
                    PickledSigParam::Types(_) => None,
                    PickledSigParam::Term(t) => Some(t),
                })
                .collect();
            (params, result)
        };
        match (self.pickled_signature(a, ""), self.pickled_signature(b, "")) {
            (Some(of_a), Some(of_b)) => shown(of_a) == shown(of_b),
            _ => true,
        }
    }

    /// Whether the declaration `r` is the std's own, of a file of `std/`: a root no join of a
    /// program's or a library's class renames (`suffix_clashing_roots`).
    fn std_declared(&self, r: SymId) -> bool {
        self.std_source(self.syms.sym(r).file)
    }

    /// Whether a root of `m` is the std's declaration (`std_declared`): `m` is then reached by the
    /// name the std gives that root.
    fn std_rooted(&mut self, m: SymId) -> bool {
        let roots = self.roots_of(m);
        roots.iter().any(|&r| self.std_declared(r))
    }

    /// Two methods of a library class that the output cannot tell apart by name; the census
    /// records them, since a program that calls neither is unaffected.
    fn note_name_clash(&mut self, c: ClassId, name: Name) {
        let what = format!("{}.{}", self.class_path(c), self.name_str(name));
        if self.loaded.is_some() {
            self.with_loader(|w| {
                let loaded = w.loaded_mut();
                if !loaded.bodies.name_clashes.contains(&what) {
                    loaded.bodies.name_clashes.push(what);
                }
            });
        }
    }

    pub(super) fn settle_member(&mut self, c: ClassId, name: Name) {
        self.settled_entry(c, name);
    }

    /// The entry of `c` for `name` with the inherited alternatives merged in.
    fn settled_entry(&mut self, c: ClassId, name: Name) -> Option<SymId> {
        let &entry = self.syms.class(c).members.get(&name)?;
        self.settled(c, name, entry)
    }

    /// `entry`, read as the member `name` of `c`, settled: merged when it is pending, and
    /// read again when another worker settled it between the two reads. A worker publishes
    /// the class's members before the entry's flag (`Worker::lock_released`), so an entry
    /// found settled that the class no longer holds was replaced, and the class's is current.
    #[inline]
    pub(super) fn settled(&mut self, c: ClassId, name: Name, entry: SymId) -> Option<SymId> {
        if self.syms.sym(entry).merge_pending {
            // A lookup of the name from inside its own merge reads the entry as it stands.
            if self.merging.contains(&entry) {
                return Some(entry);
            }
            return self.merge_inherited(c, entry);
        }
        if self.forked && self.shared_class(c) {
            return self.syms.class(c).members.get(&name).copied();
        }
        Some(entry)
    }

    /// `name$Int$String`: the erased parameter types, by their simple names unless another
    /// alternative of `set` would get the same ones. Alternatives that erasure tells apart by
    /// their results alone carry the result as well: `map$Function1$$List`.
    fn suffixed_name(&mut self, m: SymId, set: SymId) -> Name {
        let simple = self.erased_signature(m, false);
        let others: Vec<SymId> = self.syms.alternatives(set).unwrap_or(&[]).iter().copied().filter(|&a| a != m).collect();
        let alike: Vec<SymId> = others.into_iter().filter(|&a| self.erased_signature(a, false) == simple).collect();
        let suffix = if alike.is_empty() {
            simple
        } else {
            let qualified = self.erased_signature(m, true);
            if alike.iter().any(|&a| self.erased_signature(a, true) == qualified) {
                format!("{}$${}", simple, self.erased_result(m, false))
            } else {
                qualified
            }
        };
        let full = format!("{}${}", self.name_ref(self.syms.sym(m).name), suffix);
        self.interner.intern(&full)
    }

    pub(super) fn erased_result(&mut self, m: SymId, qualified: bool) -> String {
        let ret = self.sig_of(m).ret;
        let mut out = String::new();
        self.erased_name(ret, qualified, 0, &mut out);
        out
    }

    /// The parameter types of `m` after erasure, `$`-separated; `0` for none.
    pub(crate) fn erased_signature(&mut self, m: SymId, qualified: bool) -> String {
        let sig = self.parameters_arc(m);
        let mut out = String::new();
        for p in sig.clauses.iter().flat_map(|c| c.params.iter()) {
            if !out.is_empty() {
                out.push('$');
            }
            if p.by_name {
                out.push_str("Function0");
            } else if p.repeated {
                out.push_str("Seq");
            } else {
                self.erased_name(p.ty, qualified, 0, &mut out);
            }
        }
        if out.is_empty() {
            out.push('0');
        }
        out
    }

    pub(super) fn erased_name(&mut self, t: TypeId, qualified: bool, depth: u32, out: &mut String) {
        let t = self.deref(t);
        if depth > 16 {
            out.push_str("Any");
            return;
        }
        match self.types.get(t) {
            Type::Class(c, args) => {
                if self.syms.class(c).kind == ClassKind::Opaque {
                    self.complete_class(c);
                }
                let info = self.syms.class(c);
                if let (ClassKind::Opaque, Some(under)) = (info.kind, info.underlying) {
                    let subst: Subst = info.tparams.iter().copied().zip(self.types.items(args).iter().copied()).collect();
                    let under = self.types.subst(under, &subst);
                    return self.erased_name(under, qualified, depth + 1, out);
                }
                if qualified {
                    self.owner_path(info.owner, out);
                }
                out.push_str(self.interner.get(self.syms.class(c).name));
                if c == self.b.array {
                    out.push('_');
                    let elem = self.types.items(args)[0];
                    self.erased_name(elem, qualified, depth + 1, out);
                }
            }
            Type::Ctor(c) => out.push_str(self.interner.get(self.syms.class(c).name)),
            Type::Param(p) | Type::AppParam(p, _) => {
                let upper = self.syms.tparam(p).upper;
                self.erased_name(upper, qualified, depth + 1, out)
            }
            // `Null` erases to what stands next to it, as `C | Null` is a `C` after erasure;
            // members that erase alike (`Functor[F] | Derived[Functor[F]]`, an opaque `Derived`)
            // erase to that, others to their join.
            Type::Union(..) => {
                let mut members = Vec::new();
                self.union_alternatives(t, &mut members);
                members.retain(|&m| m != self.b.t_null);
                let mut names: Vec<String> = Vec::with_capacity(members.len());
                for &m in &members {
                    let mut name = String::new();
                    self.erased_name(m, qualified, depth + 1, &mut name);
                    names.push(name);
                }
                names.dedup();
                let rest = match members[..] {
                    [] => self.b.t_null,
                    [one] => one,
                    _ if names.len() == 1 => return out.push_str(&names[0]),
                    _ => members[1..].iter().fold(members[0], |acc, &m| self.types.union(acc, m)),
                };
                if !matches!(self.types.get(rest), Type::Union(..)) {
                    return self.erased_name(rest, qualified, depth + 1, out);
                }
                // dotty's `erasedLub` of the parts' classes (`Tag | Other` is a `Serializable`).
                if let Some(super::site::Erased::Of(c, 0)) = self.stable_erasure(rest) {
                    let erased = self.types.class(c, &[]);
                    return self.erased_name(erased, qualified, depth + 1, out);
                }
                match self.class_of(rest) {
                    Some(c) => {
                        let joined = self.types.class(c, &[]);
                        self.erased_name(joined, qualified, depth + 1, out)
                    }
                    None => out.push_str("Any"),
                }
            }
            Type::Alias(a, args) => match self.alias_expansion(a, args) {
                Some(expanded) if expanded != t => self.erased_name(expanded, qualified, depth + 1, out),
                _ => out.push_str("Any"),
            },
            // Either order of the members erases alike.
            Type::Inter(a, b) => {
                let (mut x, mut y) = (String::new(), String::new());
                self.erased_name(a, qualified, depth + 1, &mut x);
                self.erased_name(b, qualified, depth + 1, &mut y);
                out.push_str(if x <= y { &x } else { &y });
            }
            Type::Lit(_) => {
                let class = self.widen_lit(t);
                self.erased_name(class, qualified, depth + 1, out)
            }
            // A singleton path erases as what it stands for (dotty's erasure of a `TermRef`, its
            // underlying type): a stable forwarder's result.
            Type::Select(..) | Type::Term(_) => {
                let under = self.widen_path(t);
                if under != t {
                    self.erased_name(under, qualified, depth + 1, out)
                } else {
                    out.push_str("Any")
                }
            }
            Type::Nothing => out.push_str("Nothing"),
            // A class through a path (`ShaderDSLOps.this.vec2`, ultraviolet's) erases to the class,
            // an abstract member to its bound's, as dotty's `TypeErasure` erases them.
            Type::Nested(..) | Type::Member(..) => match self.class_of(t) {
                Some(c) => {
                    let class = self.types.class(c, &[]);
                    self.erased_name(class, qualified, depth + 1, out)
                }
                None => out.push_str("Any"),
            },
            _ => out.push_str("Any"),
        }
    }

    fn owner_path(&self, owner: Owner, out: &mut String) {
        owner_path(&self.syms, self.interner, owner, out)
    }

    /// Names every alternative of an overloaded name; two of one class that end up with one
    /// name cannot both be called.
    pub(super) fn name_alternatives(&mut self, set: SymId) {
        let alts: Vec<SymId> = self.syms.alternatives(set).unwrap_or(&[]).to_vec();
        let mut names: Vec<Option<Name>> = alts.iter().map(|&a| self.dispatch_name(a)).collect();
        self.check_single_default(set, &alts);
        if self.syms.sym(set).name == names::APPLY_DYNAMIC {
            self.check_dynamic_overload(set, &alts);
        }
        if let Owner::Class(c) = self.syms.sym(set).owner {
            match self.syms.class(c).js {
                JsKind::Scala => {}
                // The alternatives of a facade are the ways to call one JavaScript function.
                JsKind::Native => return,
                JsKind::Object => {
                    let own: Vec<SymId> = alts.iter().copied().filter(|&a| self.syms.sym(a).owner == Owner::Class(c)).collect();
                    if let Some(&second) = own.get(1).or(own.first()) {
                        let info = self.syms.sym(second);
                        let (file, span) = (info.file, info.span);
                        let msg = format!(
                            "method {} is overloaded in {}, a JavaScript class: its instances have one method of that name, and choosing between the alternatives at run time is not supported",
                            self.name_str(info.name),
                            self.class_description(c)
                        );
                        self.diags.error_by(crate::source::Group::Own, file, span, msg);
                    }
                    return;
                }
            }
        }
        // An inline method that is no member of the output has no name to meet another's.
        let mut nameless = Vec::with_capacity(alts.len());
        for &a in alts.iter() {
            let n = self.nameless_inline(a);
            nameless.push(n);
        }
        let inline = |_: &Self, a: SymId| nameless[alts.iter().position(|&x| x == a).unwrap()];
        let c = match self.syms.sym(set).owner {
            Owner::Class(c) => c,
            _ => {
                for i in 0..alts.len() {
                    for j in i + 1..alts.len() {
                        let named_alike = names[i] == names[j] && !inline(self, alts[i]) && !inline(self, alts[j]);
                        if named_alike || self.identical_parameters(alts[i], alts[j]) {
                            self.report_double_definition(alts[i], alts[j]);
                        }
                    }
                }
                return;
            }
        };
        // An alternative whose name is being computed up the stack has none to compare yet.
        if alts.iter().any(|&a| self.syms.sym(a).dispatch == Dispatch::IN_PROGRESS) {
            return;
        }
        for i in 0..alts.len() {
            for j in i + 1..alts.len() {
                let own = |t: &Self, a: SymId| t.syms.sym(a).owner == Owner::Class(c);
                let both_own = own(self, alts[i]) && own(self, alts[j]);
                let named_alike = names[i] == names[j] && !inline(self, alts[i]) && !inline(self, alts[j]);
                // Two definitions with the same parameter types differ in their results at most.
                let same_name = named_alike || (both_own && self.identical_parameters(alts[i], alts[j]));
                // A class of a jar passed scalac's check of double definitions: what teq's erasure
                // does not tell apart (a `@targetName` it does not read, a default getter beside a
                // method of that name and result) is named apart like a diamond.
                let library = self.is_library_class(c) || (self.syms.class(c).owner == Owner::Local && self.in_jar(self.syms.class(c).file));
                if !same_name || (both_own && !library && self.report_double_definition(alts[i], alts[j])) {
                    continue;
                }
                let name = self.syms.sym(alts[i]).name;
                // Two of the class's own that one target name gives one output name, which their
                // erasures tell apart (dotty's `matches` holds of neither pair: tyrian's
                // `@targetName("button-no_attrs-list")` on `button[M](children: List[Elem[M]])` and
                // on `button[M]`): the later one is named apart by its erased signature.
                if both_own && !library {
                    let later = if self.syms.sym(alts[i]).span.start <= self.syms.sym(alts[j]).span.start { j } else { i };
                    names[later] = Some(self.name_apart(alts[later], set));
                    continue;
                }
                // A library's diamond is named apart: each of the two methods takes its erased
                // signature as its suffix, as the alternatives of one declaration do. Where one
                // of the two is declared below the other, or in a jar where the other is the
                // std's or the program's (zio's `ChunkIterator.++` beside `IterableOps.++` in a
                // class that takes both), that one alone takes the suffix, and the other keeps
                // the name the classes that know only it call it by; not when that one
                // overrides a method, whose callers know it by the name of what it overrides
                // (monocle's `PTraversal.some` overrides `PSetter.some` beside `Fold.some`).
                if library {
                    self.note_name_clash(c, name);
                    let class_of = |t: &Self, a: SymId| match t.syms.sym(a).owner {
                        Owner::Class(k) => Some(k),
                        _ => None,
                    };
                    let below = |t: &Self, a: SymId, b: SymId| match (class_of(t, a), class_of(t, b)) {
                        (Some(x), Some(y)) => x != y && t.syms.class(x).base_types.iter().any(|&(k, _)| k == y),
                        _ => false,
                    };
                    let from_jar = |t: &Self, a: SymId| class_of(t, a).map_or(false, |k| t.is_library_class(k));
                    let root = |t: &mut Self, a: SymId| *t.roots_of(a) == [a];
                    // One of the two reached by a name the std gives its root keeps that name: the other
                    // alone takes the suffix.
                    let (std_i, std_j) = (self.std_rooted(alts[i]), self.std_rooted(alts[j]));
                    let apart: &[usize] = if std_i && !std_j {
                        &[j]
                    } else if std_j && !std_i {
                        &[i]
                    } else if below(self, alts[i], alts[j]) && root(self, alts[i]) {
                        &[i]
                    } else if below(self, alts[j], alts[i]) && root(self, alts[j]) {
                        &[j]
                    } else if from_jar(self, alts[i]) && !from_jar(self, alts[j]) && root(self, alts[i]) {
                        &[i]
                    } else if from_jar(self, alts[j]) && !from_jar(self, alts[i]) && root(self, alts[j]) {
                        &[j]
                    } else {
                        &[i, j]
                    };
                    for &k in apart {
                        if names[k].is_none() {
                            names[k] = Some(self.name_apart(alts[k], set));
                        }
                    }
                    continue;
                }
                // Two the std's roots name alike keep the std's name both: the class that joins them is
                // not told apart here. Two that share a suffixed name are refused as any two are.
                if names[i].is_none() && self.std_rooted(alts[i]) && self.std_rooted(alts[j]) {
                    continue;
                }
                let msg = format!(
                    "{} inherits {} as {} and as {}, which are both called {} in the JavaScript output, since no ancestor declares the two together; declare the alternatives in one trait",
                    self.class_description(c),
                    self.name_str(name),
                    self.sig_string(alts[i]),
                    self.sig_string(alts[j]),
                    self.name_str(names[i].unwrap_or(name)),
                );
                let (file, span) = (self.syms.class(c).file, self.syms.class(c).span);
                self.diags.error_by(crate::source::Group::Own, file, span, msg);
            }
        }
    }

    /// Names `m`, a method of a library class that shares its output name with an unrelated
    /// one, by its erased signature, along with the methods overriding it in the classes named
    /// so far, whose names were settled from its plain one: the jars' classes compiled so far,
    /// and the program's and the std's once the final pass has named them.
    fn name_apart(&mut self, m: SymId, set: SymId) -> Name {
        let n = self.suffixed_name(m, set);
        self.syms.sym_mut(m).dispatch = Dispatch::named(n);
        let name = self.syms.sym(m).name;
        let Owner::Class(owner) = self.syms.sym(m).owner else { return n };
        let classes: Vec<ClassId> = self.syms.classes.entries().map(|(i, _)| ClassId(i)).collect();
        // A metadata-only read of every class, the ids of its bases alone (`class_raw`).
        let below: Vec<ClassId> = classes
            .into_iter()
            .filter(|&k| k != owner && self.names_settled(k) && self.syms.class_raw(k).base_types.iter().any(|&(b, _)| b == owner))
            .collect();
        for k in below {
            let bases = self.met_base_types(k);
            let Some(&(_, owner_ty)) = bases.iter().find(|&&(b, _)| b == owner) else { continue };
            let mut i = 0;
            while let Some(p) = self.own_alternative(k, name, i) {
                i += 1;
                if p != m && matches!(self.syms.sym(p).kind, SymKind::Def | SymKind::Val) && !self.syms.sym(p).dispatch.is_named() && self.same_parameters(k, &bases, p, m, owner_ty) {
                    self.syms.sym_mut(p).dispatch = Dispatch::named(n);
                }
            }
        }
        n
    }

    /// Whether the members of `k` have the names they go by in the output, as far as anything
    /// settled so far: a jar's class once compiled, any other class once the final pass ran.
    fn names_settled(&self, k: ClassId) -> bool {
        let info = self.syms.class_raw(k);
        info.named_for_output || (self.alternatives_named && !self.in_jar(info.file))
    }

    /// `RefChecks.checkOverloadedRestrictions`'s "doomed attempt to overload applyDynamic": a class of the program
    /// that derives from `scala.Dynamic` and whose `applyDynamic` has two alternatives or more, told at the last
    /// the class declares (the reference groups the alternatives by `symbol.typeParams.length`, which is 0 for
    /// every method, and tells the first of the member's alternatives: scalac 3.8.4 refuses two alternatives of
    /// different numbers of type parameters at the second's name).
    #[cold]
    #[inline(never)]
    fn check_dynamic_overload(&mut self, set: SymId, alts: &[SymId]) {
        let Owner::Class(c) = self.syms.sym(set).owner else { return };
        if alts.len() < 2 || !self.program_source(self.syms.class(c).file) || !self.class_derives_dynamic(c) {
            return;
        }
        let Some(&last) = alts.iter().filter(|&&a| self.syms.sym(a).owner == Owner::Class(c)).max_by_key(|&&a| self.syms.sym(a).span.start) else { return };
        let (file, span) = (self.syms.sym(last).file, self.syms.sym(last).span);
        let msg = "implementation restriction: applyDynamic cannot be overloaded except by methods with different numbers of type parameters, e.g. applyDynamic[T1](method: String)(arg: T1) and applyDynamic[T1, T2](method: String)(arg1: T1, arg2: T2)";
        self.diags.late_error_of(file, span, msg.to_string(), crate::source::PHASE_REFCHECKS);
    }

    /// Default arguments are allowed on one of the alternatives that a scope defines. dotty's
    /// `checkNoDoubleDeclaration` (Checking.scala 1383) asks `hasDefaultParams` of each declaration: its own
    /// default, or one of a member it overrides (SymDenotations.scala 1003-1012), so an override that drops the
    /// overridden member's default still has defaults. The overridden members are read for a program's own
    /// declarations alone (the std's and the loaded classes' were checked where they were compiled).
    fn check_single_default(&mut self, set: SymId, alts: &[SymId]) {
        let owner = self.syms.sym(set).owner;
        let declared: Vec<SymId> = alts.iter().copied().filter(|&a| self.syms.sym(a).owner == owner).collect();
        if declared.len() < 2 {
            return;
        }
        let mut with_defaults: Vec<SymId> = Vec::new();
        for &a in &declared {
            let sig = self.parameters_of(a);
            let own = sig.clauses.iter().any(|c| c.params.iter().any(|p| p.has_default));
            let count: usize = sig.clauses.iter().map(|c| c.params.len()).sum();
            if own || (self.program_source(self.syms.sym(a).file) && (0..count).any(|i| self.default_declarer(a, i).is_some_and(|d| d != a))) {
                with_defaults.push(a);
            }
        }
        with_defaults.sort_by_key(|&a| self.syms.sym(a).span.start);
        if let Some(&second) = with_defaults.get(1) {
            let info = self.syms.sym(second);
            let (file, span) = (info.file, info.span);
            let msg = format!("two or more overloaded variants of method {} have default arguments", self.name_str(info.name));
            self.diags.error(file, span, msg);
        }
    }

    /// scalac's E120: two definitions of one scope that erasure does not tell apart. With the
    /// same parameter types the second one is a plain redefinition.
    pub(super) fn report_double_definition(&mut self, first: SymId, second: SymId) -> bool {
        // An export's forwarder is entered after the class's own definitions, so it is the second
        // of the two (dotty's `checkNoDoubleDeclaration` over the class's declarations in order).
        let forwarder = |t: &Self, s: SymId| t.syms.is_forwarder(s);
        let (first, second) = match (forwarder(self, first), forwarder(self, second)) {
            (true, false) => (second, first),
            (false, true) => (first, second),
            _ if self.syms.sym(first).span.start <= self.syms.sym(second).span.start => (first, second),
            _ => (second, first),
        };
        let identical = self.identical_parameters(first, second) && self.syms.sym(first).name != names::INIT && !forwarder(self, second);
        let (a, b) = (self.erased_signature(first, true), self.erased_signature(second, true));
        if !identical && (a != b || self.erased_result(first, true) != self.erased_result(second, true)) {
            return false;
        }
        // Declarations of distinct target names are never one declaration twice (dotty's
        // `Denotation.matches`), parameters alike or not.
        if self.target_name(first) != self.target_name(second) {
            return true;
        }
        let name = self.syms.sym(first).name;
        let (file, span) = (self.syms.sym(second).file, self.syms.sym(second).span);
        let msg = if identical {
            self.already_defined(name, first)
        } else {
            let line = |t: &Self, s: SymId| {
                let info = t.syms.sym(s);
                crate::source::locate(&t.source(info.file).text, info.span.start as usize).0
            };
            let place = match self.syms.sym(first).owner {
                Owner::Class(c) => format!(" in {}", self.class_description(c)),
                _ => String::new(),
            };
            // A forwarder is final; a parameterless definition is `def x: T`.
            let fin = |t: &Self, s: SymId| if forwarder(t, s) { "final " } else { "" };
            let shown = |t: &mut Self, s: SymId| {
                // A stable forwarder's singleton result shows as what it stands for, as scalac's
                // message gives it (`final def color: String`).
                let sig = t.sig_arc(s);
                if forwarder(t, s) && sig.tparams.is_empty() && sig.clauses.is_empty() && matches!(t.types.get(sig.ret), Type::Select(..) | Type::Term(_)) {
                    let under = t.widen_path(sig.ret);
                    return format!(": {}", t.show(under));
                }
                let text = t.sig_string(s);
                if text.starts_with('(') || text.starts_with('[') { text } else { format!(": {}", text) }
            };
            format!(
                "Conflicting definitions:\n{}def {n}{} {place}at line {} and\n{}def {n}{} {place}at line {}\nhave the same type after erasure.",
                fin(self, first),
                shown(self, first),
                line(self, first),
                fin(self, second),
                shown(self, second),
                line(self, second),
                n = self.name_str(name),
                place = if place.is_empty() { String::new() } else { format!("{} ", &place[1..]) },
            )
        };
        self.diags.error(file, span, msg);
        true
    }

    /// `report_double_definition` of a member the rule synthesizes (`bit` of `synthetic::MEMBERS`)
    /// and `declared`, the class's own deferred declaration it is entered beside; the synthesized
    /// one is shown as dotty's `syntheticDef` makes it, without a line.
    pub(super) fn report_synthesized_double_definition(&mut self, c: ClassId, bit: u16, declared: SymId) {
        use crate::tir::synthetic;
        let synthesized = match bit {
            synthetic::HASH_CODE => "hashCode(): Int",
            synthetic::EQUALS => "equals(x$0: Any): Boolean",
            synthetic::TO_STRING => "toString(): String",
            synthetic::CAN_EQUAL => "canEqual(that: Any): Boolean",
            synthetic::PRODUCT_ARITY => "productArity: Int",
            synthetic::PRODUCT_PREFIX => "productPrefix: String",
            synthetic::PRODUCT_ELEMENT => "productElement(n: Int): Any",
            synthetic::PRODUCT_ELEMENT_NAME => "productElementName(n: Int): String",
            _ => "ordinal: Int",
        };
        let info = self.syms.sym(declared);
        let (file, span, name, overrides) = (info.file, info.span, info.name, info.mods & crate::ast::mods::OVERRIDE != 0);
        let line = crate::source::locate(&self.source(file).text, span.start as usize).0;
        let text = self.sig_string(declared);
        let shown = if text.starts_with('(') || text.starts_with('[') { text } else { format!(": {}", text) };
        let place = self.class_description(c);
        // The declaration's erasure, its parameter lists joined and its names kept (`(o: Object):
        // Boolean`).
        let sig = self.parameters_arc(declared);
        let mut erased = String::from("(");
        for (i, p) in sig.clauses.iter().flat_map(|cl| cl.params.iter()).enumerate() {
            if i > 0 {
                erased.push_str(", ");
            }
            erased.push_str(&self.name_str(p.name));
            erased.push_str(": ");
            let piece = self.erased_shown(p.ty);
            erased.push_str(&piece);
        }
        erased.push_str("): ");
        let ret = self.sig_of(declared).ret;
        let piece = self.erased_shown(ret);
        erased.push_str(&piece);
        // The hint is for a pair neither of which is renamed already.
        let hint = if self.target_name_of(declared).is_some() {
            ""
        } else {
            "\n\nConsider adding a @targetName annotation to one of the conflicting definitions\nfor disambiguation."
        };
        let msg = format!(
            "Conflicting definitions:\noverride def {synthesized} in {place} and\n{}def {}{shown} in {place} at line {line}\nhave the same type {erased} after erasure.{hint}",
            if overrides { "override " } else { "" },
            self.name_str(name),
        );
        // Erasure's error (`checkNoDoubleDeclaration`), which a typer that reported one hides.
        self.diags.late_error_of(file, span, msg, crate::source::PHASE_ERASURE);
    }

    /// A type's erasure as scalac shows it, its class by its simple name (`Object` for `Any`).
    pub(super) fn erased_shown(&mut self, t: TypeId) -> String {
        match self.stable_erasure(t) {
            Some(super::site::Erased::Of(c, dims)) => {
                let base = if c == self.b.any_ref { "Object".to_string() } else { self.name_ref(self.syms.class(c).name).to_string() };
                (0..dims).fold(base, |s, _| format!("Array[{s}]"))
            }
            _ => {
                let mut out = String::new();
                self.erased_name(t, false, 0, &mut out);
                out
            }
        }
    }

    pub(super) fn identical_parameters(&mut self, a: SymId, b: SymId) -> bool {
        let types = |sig: &MethodSig| sig.tparams.is_empty().then(|| sig.clauses.iter().flat_map(|c| c.params.iter().map(|p| (p.ty, p.by_name, p.repeated))).collect::<Vec<_>>());
        let ta = types(self.parameters_of(a));
        let tb = types(self.parameters_of(b));
        let canonical = |v: Option<Vec<(TypeId, bool, bool)>>| v.map(|v| v.into_iter().map(|(t, n, r)| (self.canon(t), n, r)).collect::<Vec<_>>());
        ta.is_some() && canonical(ta) == canonical(tb)
    }

    /// Settles what no lookup has settled and names the alternatives of every overloaded name,
    /// so that the output does not depend on which of them the program happened to call.
    pub(super) fn name_all_alternatives(&mut self) {
        let sets = self.name_overload_sets();
        let getters = self.name_recorded_getter_alternatives();
        if sets || getters {
            self.add_bridges();
        }
    }

    /// A recorded default occupies the getter's property in its class and subclasses, just as
    /// the DefaultGetter member does in a class converted from a pickle.
    fn name_recorded_getter_alternatives(&mut self) -> bool {
        let mut getters: FxMap<Name, Vec<ClassId>> = FxMap::default();
        for tc in self.prog.classes.iter() {
            for &f in &tc.methods {
                let fun = &self.prog.funs[f.idx()];
                let method = self.syms.dispatch_name(fun.sym);
                for (i, _) in fun.own_defaults() {
                    if let Some(name) = self.interner.lookup(&format!("{}$default${}", self.name_ref(method), i + 1)) {
                        getters.entry(name).or_default().push(tc.id);
                    }
                }
            }
        }
        let mut collisions = Vec::new();
        for tc in self.prog.classes.iter() {
            for &f in &tc.methods {
                let m = self.prog.funs[f.idx()].sym;
                let name = self.syms.dispatch_name(m);
                let Some(owners) = getters.get(&name) else { continue };
                if self.syms.getter_mark(self.interner, m).is_none() && self.syms.class(tc.id).base_types.iter().any(|(b, _)| owners.contains(b)) {
                    collisions.push(m);
                }
            }
        }
        if collisions.is_empty() {
            return false;
        }
        for &m in &collisions {
            for &r in self.roots_of(m).iter() {
                self.suffixed_roots.insert(r, ());
                self.syms.sym_mut(r).dispatch = Dispatch::UNKNOWN;
                self.dispatch_pending.push(r);
            }
        }
        self.suffix_clashing_roots(&collisions);
        self.settle_dispatch_pending();
        true
    }

    fn name_overload_sets(&mut self) -> bool {
        let mut members: Vec<SymId> = std::mem::take(&mut self.dispatch_pending);
        for (c, entry) in std::mem::take(&mut self.unsettled_std_entries) {
            if self.syms.sym(entry).merge_pending {
                self.merge_inherited(c, entry);
            }
            if self.syms.alternatives(entry).is_none() {
                members.push(entry);
            }
        }
        let mut i = 0;
        while i < self.syms.overloads.len() {
            let set = self.syms.overloads[i].0;
            if let (true, Owner::Class(c)) = (self.syms.sym(set).merge_pending, self.syms.sym(set).owner) {
                if !self.in_jar(self.syms.sym(set).file) {
                    self.merge_inherited(c, set);
                }
            }
            i += 1;
        }
        if self.syms.overloads.is_empty() && members.is_empty() && self.named_like.is_empty() {
            self.alternatives_named = true;
            return false;
        }
        // The sets that settling an entry merges while the roots are told apart (a std class
        // entered on demand) are told apart in the loop, before they are named.
        let mut suffixed = self.syms.overloads.len();
        self.suffix_clashing_roots(&members);
        members.extend(std::mem::take(&mut self.dispatch_pending));
        self.alternatives_named = true;
        let mut i = 0;
        while i < self.syms.overloads.len() {
            // A pass the naming of a set ran meanwhile (a std file's late batch) told them apart.
            if i >= suffixed {
                suffixed = self.syms.overloads.len();
                if self.roots_told < suffixed {
                    self.suffix_clashing_roots(&[]);
                }
            }
            let set = self.syms.overloads[i].0;
            if !self.in_jar(self.syms.sym(set).file) && !self.syms.sym(set).superseded {
                self.name_alternatives(set);
            }
            i += 1;
        }
        members.extend(std::mem::take(&mut self.dispatch_pending));
        for m in members {
            self.dispatch_name(m);
        }
        // A root told apart by a later round, whose set the loop had passed, is named now:
        // the names are the same whichever order the sets stand in.
        let mut roots: Vec<SymId> = self.suffixed_roots.iter().map(|(&s, _)| s).collect();
        roots.sort_unstable();
        for r in roots {
            if self.syms.sym(r).dispatch == Dispatch::UNKNOWN {
                self.dispatch_name(r);
            }
        }
        for (m, root) in std::mem::take(&mut self.named_like) {
            self.name_like(m, root);
        }
        true
    }

    /// Names the alternatives of the overload sets entered since `from`, those of a std file
    /// entered after the final passes, and the members whose names wait on them.
    pub(super) fn name_late_alternatives(&mut self, from: usize) {
        // The sets the merges below settle are told apart and named after them, with every set
        // from `from`, once: no merge reruns the roots' pass for its own set (`settle_merged`).
        let outer_batch = std::mem::replace(&mut self.naming_late_batch, true);
        let mut members: Vec<SymId> = std::mem::take(&mut self.dispatch_pending);
        for (c, entry) in std::mem::take(&mut self.unsettled_std_entries) {
            if self.syms.sym(entry).merge_pending {
                self.merge_inherited(c, entry);
            }
            if self.syms.alternatives(entry).is_none() {
                members.push(entry);
            }
        }
        let mut i = from;
        while i < self.syms.overloads.len() {
            let set = self.syms.overloads[i].0;
            if let (true, Owner::Class(c)) = (self.syms.sym(set).merge_pending, self.syms.sym(set).owner) {
                if !self.in_jar(self.syms.sym(set).file) {
                    self.merge_inherited(c, set);
                }
            }
            i += 1;
        }
        self.naming_late_batch = outer_batch;
        // The roots suffixed so far and the new ones name what overrides them, in every class.
        let mut suffixed = self.syms.overloads.len();
        self.suffix_clashing_roots(&members);
        members.extend(std::mem::take(&mut self.dispatch_pending));
        let mut i = from;
        while i < self.syms.overloads.len() {
            // A pass the naming of a set ran meanwhile (a std file's late batch) told them apart.
            if i >= suffixed {
                suffixed = self.syms.overloads.len();
                if self.roots_told < suffixed {
                    self.suffix_clashing_roots(&[]);
                }
            }
            let set = self.syms.overloads[i].0;
            if !self.in_jar(self.syms.sym(set).file) && !self.syms.sym(set).superseded {
                self.name_alternatives(set);
            }
            i += 1;
        }
        members.extend(std::mem::take(&mut self.dispatch_pending));
        for m in members {
            self.dispatch_name(m);
        }
        for (m, root) in std::mem::take(&mut self.named_like) {
            self.name_like(m, root);
        }
    }

    /// Where the type arguments a class passes to its parents make an inherited declaration and
    /// an inherited method one member (`myMethod(t: T)` of a `Simple[T]` and `myMethod(t:
    /// String)` of a `Sized[T] extends Simple[T]`, in a `class Bad extends Sized[String]`), the
    /// two may go by different names in the output: the class gets a bridge from the name of
    /// the declaration to the implementation.
    pub(super) fn add_bridges(&mut self) {
        self.bridge_classes(|_, _| true);
    }

    /// The bridges of the classes a retype makes anew, those of `files`
    /// (`Symbols::class_of_files`). Every other class keeps the bridges its check gave it: a
    /// library class is bridged once when it is compiled, with the names settled by then, and a
    /// fresh build settles the names of its library members while it reaches them, after its
    /// own bridges are made.
    pub(super) fn add_bridges_of(&mut self, files: &[FileId]) {
        self.bridge_classes(|syms, c| syms.class_of_files(c, files));
    }

    fn bridge_classes(&mut self, of: impl Fn(&Symbols, ClassId) -> bool) {
        for i in 0..self.syms.classes.len() {
            let c = ClassId(i as u32);
            if self.in_jar(self.syms.class(c).file) || !of(&self.syms, c) {
                continue;
            }
            self.inherit_overloads(c);
        }
        for i in 0..self.prog.classes.len() {
            let c = self.prog.classes[i].id;
            if !of(&self.syms, c) {
                continue;
            }
            let bridges = self.bridges_of(c, Some(i));
            self.prog.classes[i].bridges = bridges;
            if crate::tir::pairs_dump().is_some() {
                self.dump_own_names_at(i);
            }
        }
    }

    fn inherit_overloads(&mut self, c: ClassId) {
        let inherits = self.syms.class(c).base_types.iter().skip(1).any(|&(b, _)| self.syms.class(b).has_overloads);
        if inherits {
            self.syms.class_mut(c).has_overloads = true;
        }
    }

    /// The bridges of a class checked after the final passes ran: a std class the reach pass
    /// met.
    pub(super) fn bridge_class(&mut self, c: ClassId) {
        self.inherit_overloads(c);
        let at = (0..self.prog.classes.len()).rev().find(|&i| self.prog.classes[i].id == c);
        if let Some(i) = at {
            if self.record_pairs_at(i) {
                self.add_inherited_defaults_at(i);
            }
        }
        let bridges = self.bridges_of(c, at);
        if let Some(tc) = self.prog.classes.rfind_mut(|tc| tc.id == c) {
            tc.bridges = bridges;
        }
    }

    fn bridges_of(&mut self, c: ClassId, at: Option<usize>) -> Vec<(SymId, SymId)> {
        let info = self.syms.class(c);
        if !info.has_overloads || info.kind == ClassKind::Trait || info.js != JsKind::Scala {
            return Vec::new();
        }
        let bases: Vec<(ClassId, TypeId)> = info.base_types.clone();
        let mut bridges: Vec<(SymId, SymId)> = Vec::new();
        for &(b, _) in &bases[1..] {
            for j in 0..self.syms.class(b).member_order.len() {
                let m = self.syms.class(b).member_order[j];
                let minfo = self.syms.sym(m);
                if minfo.kind != SymKind::Def || minfo.is_extension || self.is_private(m) {
                    continue;
                }
                if !(minfo.alternative || minfo.meets_inherited || minfo.dispatch.is_named()) {
                    continue;
                }
                let Some(implementation) = self.implementation_of(c, &bases, m) else { continue };
                // The class's own method goes by the name of what it overrides, so no bridge
                // answers for it but where it overrides members of two names: it then goes by the
                // std's (`overridden_dispatch`), and a bridge answers the other. A value implementing
                // a parameterless method of an overloaded name keeps its plain name as the field's
                // accessor, so a bridge answers the method's name.
                if implementation == m {
                    continue;
                }
                let (declared, actual) = (self.dispatch_name(m), self.dispatch_name(implementation));
                if declared != actual && !bridges.iter().any(|&(d, _)| self.dispatch_name(d) == declared) {
                    bridges.push((m, implementation));
                }
            }
        }
        // The class's inherited pairs (`class_pairs`) whose two members the output names apart: a
        // trait's alternative implementing another trait's declaration in the class that mixes both,
        // answered under the declaration's name where the superclass does not answer it already.
        let pairs: Vec<crate::tir::ClassPair> = at.map(|i| self.prog.classes[i].inherited_pairs().to_vec()).unwrap_or_default();
        let walk = bridges.len() as u32;
        if let Some(l) = at.and_then(|i| self.prog.classes[i].lists.as_deref_mut()) {
            l.pair_bridges_from = walk;
        }
        for p in pairs {
            let (o, d) = (p.overriding, p.overridden);
            let both_methods = self.syms.sym(o).kind == SymKind::Def && self.syms.sym(d).kind == SymKind::Def;
            if p.bridged || !both_methods || self.is_abstract_member(o) {
                continue;
            }
            let (declared, actual) = (self.dispatch_name(d), self.dispatch_name(o));
            if declared == actual || bridges.iter().any(|&(x, _)| self.dispatch_name(x) == declared) {
                continue;
            }
            // Not where a concrete member of the class's linearisation goes by that name already (another
            // trait's `f(x: Double)` beside `T`'s `f(x: Int)`): it answers the name, as JavaScript's
            // prototype has it.
            let name = self.syms.sym(d).name;
            let mut held = false;
            for &(b, _) in &bases {
                let mut k = 0;
                while let Some(x) = self.own_alternative(b, name, k) {
                    k += 1;
                    if x != d && x != o && self.syms.sym(x).kind == SymKind::Def && !self.is_abstract_member(x) && self.dispatch_name(x) == declared {
                        held = true;
                    }
                }
            }
            if !held {
                bridges.push((d, o));
            }
        }
        bridges
    }

    /// The first concrete method in the linearisation of `c` with the parameters of `m` as `c`
    /// sees them.
    pub(super) fn implementation_of(&mut self, c: ClassId, bases: &[(ClassId, TypeId)], m: SymId) -> Option<SymId> {
        let name = self.syms.sym(m).name;
        let Owner::Class(mc) = self.syms.sym(m).owner else { return None };
        let &(_, m_owner) = bases.iter().find(|&&(b, _)| b == mc)?;
        let parameterless = self.sig_of(m).clauses.iter().all(|cl| cl.is_using);
        for &(b, _) in bases {
            let mut k = 0;
            while let Some(s) = self.own_alternative(b, name, k) {
                k += 1;
                let kind = self.syms.sym(s).kind;
                let value = parameterless && matches!(kind, SymKind::Val | SymKind::Var);
                if !(kind == SymKind::Def || value) || self.is_abstract_member(s) || self.is_private(s) {
                    continue;
                }
                if s == m || value || (self.same_parameters(c, bases, s, m, m_owner) && self.same_target_name(s, m)) {
                    return Some(s);
                }
            }
        }
        None
    }

    /// Whether `a` and `b` go by one target name, the condition dotty's `Denotation.matches` puts
    /// before the signatures: `@targetName("twice-String") def twice(x: Int)` is no
    /// implementation of `@targetName("twice-Int") def twice(x: Int)`. Read only where a source
    /// of the two declares a target name, or a jar's may.
    pub(super) fn same_target_name(&mut self, a: SymId, b: SymId) -> bool {
        let declares = |t: &mut Self, s: SymId| {
            let f = t.syms.sym(s).file;
            t.in_jar(f) || t.file_declares_target_name(f)
        };
        if !declares(self, a) && !declares(self, b) {
            return true;
        }
        let (na, nb) = (self.syms.sym(a).name, self.syms.sym(b).name);
        self.target_name_of(a).unwrap_or(na) == self.target_name_of(b).unwrap_or(nb)
    }

    // ---- resolution ----

    fn alternatives_of(&mut self, set: SymId, recv_ty: Option<TypeId>, ctor: Option<ClassId>) -> Vec<Alt> {
        // On an intersection the parts' alternatives met (dotty's `Denotation.meet`): each a
        // denotation of its own, with the owner's instance it is seen as and the information it
        // carries (`Typer.adaptOverloaded`'s reference per alternative denotation), one symbol
        // standing for one alternative at most.
        let denoted = match (recv_ty, ctor) {
            (Some(rt), None) => {
                let name = self.syms.sym(set).name;
                self.intersection_denotations(rt, name).filter(|d| !d.is_empty())
            }
            _ => None,
        };
        let from_meet = denoted.is_some();
        let mut denots: Vec<super::subtype::Denot> = match (denoted, self.syms.alternatives(set)) {
            (Some(d), _) => d,
            (None, alts) => {
                let syms = alts.map_or_else(|| vec![set], |a| a.to_vec());
                syms.into_iter()
                    .map(|sym| {
                        let owner_ty = match (recv_ty, self.syms.sym(sym).owner) {
                            (Some(rt), Owner::Class(oc)) => self.base_type(rt, oc),
                            _ => None,
                        };
                        ((sym, owner_ty.unwrap_or(NOTHING)), None)
                    })
                    .collect()
            }
        };
        // An alternative the call site cannot access is no candidate: zio's `protected
        // someOrElse[B]`, kept for binary compatibility beside the public one.
        let restricted = crate::ast::mods::PRIVATE | crate::ast::mods::PROTECTED;
        if denots.iter().any(|((s, _), _)| self.syms.sym(*s).mods & restricted != 0) {
            let accessible: Vec<_> = denots.iter().filter(|((s, _), _)| self.is_given_accessible(*s)).cloned().collect();
            if !accessible.is_empty() {
                denots = accessible;
            }
        }
        // One of a jar that is `private[p]` or `protected[p]` is none outside `p` (http4s's
        // deprecated `private[client] def translate` beside the public one), a protected one
        // apart from subclasses.
        let qualified = |t: &Self, s: SymId| t.syms.sym(s).mods & crate::ast::mods::QUALIFIED != 0;
        if denots.iter().any(|((s, _), _)| qualified(self, *s)) {
            let accessible: Vec<_> = denots.iter().filter(|((s, _), _)| self.qualified_reachable(*s)).cloned().collect();
            if !accessible.is_empty() {
                denots = accessible;
            }
        }
        // The alternatives without a symbol, a refinement's, are one reference, whose
        // information is the last's (dotty's `designatorFor` names such a reference by its name
        // alone, and each `TermRef(prefix, name, alt)` of `adaptOverloaded` sets that one's
        // denotation): `"z"` is ambiguous among three refinements, each taking it.
        let refined: Vec<bool> = if from_meet { denots.iter().map(|d| self.is_refinement_denot(d)).collect() } else { Vec::new() };
        let shared = denots.iter().zip(&refined).filter(|(_, &r)| r).last().and_then(|(d, _)| d.1.clone());
        let mut alts: Vec<Alt> = denots
            .into_iter()
            .enumerate()
            .map(|(k, ((sym, owner_ty), info))| {
                let owner_subst = if owner_ty == NOTHING { Vec::new() } else { self.owner_subst(owner_ty) };
                if refined.get(k) == Some(&true) {
                    let sig = shared.clone().unwrap_or_else(|| self.sig_arc(sym));
                    return Alt { sym, sig: sig.clone(), owner_subst, ctor: None, info: Some(sig), denoted: from_meet.then_some(k as u32), refined: info };
                }
                let sig = match &info {
                    Some(i) => i.clone(),
                    None => self.sig_arc(sym),
                };
                Alt { sym, sig, owner_subst, ctor: None, info, denoted: from_meet.then_some(k as u32), refined: None }
            })
            .collect();
        // An object among the alternatives is applied through its `apply` (dotty's applicability of
        // a value, which selects `apply` on its type): scalacheck's `Seed.apply(a, b, c, d)`, the
        // companion of its private `case class apply`, beside `def apply(s: Long)`.
        if alts.iter().any(|a| matches!(self.syms.sym(a.sym).kind, SymKind::Object(_))) {
            let mut expanded = Vec::with_capacity(alts.len() + 1);
            for a in alts {
                let SymKind::Object(oc) = self.syms.sym(a.sym).kind else {
                    expanded.push(a);
                    continue;
                };
                self.complete_class(oc);
                let oty = self.types.class(oc, &[]);
                let Some((m, apply_owner)) = self.find_member(oty, names::APPLY) else {
                    // A case class's companion whose synthesized `apply` the constructor stands
                    // for (`constructor_next_to_apply`): applied as the constructor.
                    let case_class = self.companion_class(oc).filter(|&k| {
                        let mods = self.syms.class(k).mods;
                        mods & crate::ast::mods::CASE != 0 && mods & crate::ast::mods::ABSTRACT == 0
                    });
                    match case_class {
                        Some(k) => {
                            self.complete_class(k);
                            let info = self.syms.class(k);
                            let sig = Arc::new(MethodSig { tparams: info.tparams.clone(), clauses: info.ctor.clone(), ret: info.base_types[0].1, declared: crate::tir::NO_TYPE });
                            expanded.push(Alt { sym: a.sym, sig, owner_subst: Vec::new(), ctor: Some(k), info: None, denoted: a.denoted, refined: None });
                        }
                        None => expanded.push(a),
                    }
                    continue;
                };
                let applies: Vec<SymId> = self.syms.alternatives(m).map_or_else(|| vec![m], |alts| alts.to_vec());
                let owner_subst = self.owner_subst(apply_owner);
                for apply in applies {
                    let sig = self.sig_arc(apply);
                    expanded.push(Alt { sym: a.sym, sig, owner_subst: owner_subst.clone(), ctor: None, info: None, denoted: a.denoted, refined: None });
                }
            }
            alts = expanded;
        }
        if let Some(c) = ctor {
            self.complete_class(c);
            let info = self.syms.class(c);
            let sig = Arc::new(MethodSig { tparams: info.tparams.clone(), clauses: info.ctor.clone(), ret: info.base_types[0].1, declared: crate::tir::NO_TYPE });
            // An `apply` with the parameters of the constructor takes its place, as the one
            // scalac would synthesize for a case class is not made then; a library's synthetic
            // `apply` has them under type parameters of its own. Its parameters match clause by
            // clause, the using ones included (dotty's `Type.matchesLoosely` in
            // `Namer.invalidateIfClashingSynthetic`): a curried `apply(task)(toMessage)` leaves the
            // synthetic `apply(task, toMsg)` in place.
            let clauses = |sig: &MethodSig| -> Vec<Vec<TypeId>> { sig.clauses.iter().map(|cl| cl.params.iter().map(|p| self.canon(p.ty)).collect()).collect() };
            let ctor_clauses = clauses(&sig);
            let mut replaced = false;
            let synthesized = |t: &Self, s: SymId| t.loaded.as_ref().is_some_and(|l| l.synthetic_members.contains_key(&s));
            for a in &alts {
                // The synthesized `apply` a pickle keeps is the one the constructor stands for.
                if a.sig.tparams.len() != sig.tparams.len() || synthesized(self, a.sym) {
                    continue;
                }
                let subst: Subst = a.sig.tparams.iter().zip(&sig.tparams).map(|(&x, &y)| (x, self.types.param(y))).collect();
                let a_clauses: Vec<Vec<TypeId>> = clauses(&a.sig).iter().map(|cl| cl.iter().map(|&t| self.types.subst(t, &subst)).collect()).collect();
                if a_clauses == ctor_clauses {
                    replaced = true;
                    break;
                }
            }
            if !replaced {
                alts.push(Alt { sym: set, sig, owner_subst: Vec::new(), ctor: Some(c), info: None, denoted: None, refined: None });
            }
        }
        // A set none of whose alternatives inherits a default is passed by at once: an overloaded call asks its
        // alternatives again at every call (an intersection's denotations are their own, asked one by one).
        if ctor.is_none() && (from_meet || self.set_inherits_defaults(set)) {
            for alt in alts.iter_mut() {
                self.inherit_defaults(alt);
            }
        }
        alts
    }

    /// Whether some alternative of the set `set` (or the lone method `set`) has a parameter whose default only a
    /// member it overrides declares. A set's alternatives are fixed when it is made (`Symbols::new_overloaded`; a
    /// merge makes another set), so its answer is kept by its symbol, as each alternative's is.
    fn set_inherits_defaults(&mut self, set: SymId) -> bool {
        if let Some(r) = self.inherited_defaults_memo.get(&set) {
            return r.is_some();
        }
        let Some(alts) = self.syms.alternatives(set).map(|a| a.to_vec()) else { return self.inherited_of(set).is_some() };
        let mut any = false;
        for a in alts {
            any |= self.inherited_of(a).is_some();
        }
        self.inherited_defaults_memo.insert(set, any.then(|| Arc::from(Vec::<usize>::new())));
        any
    }

    /// The indices of the parameters of the method `m` that have a default only through a member it overrides, by its
    /// symbol: the class hierarchy settles them once, where default_declarer walks the owner's bases per parameter.
    fn inherited_of(&mut self, m: SymId) -> Option<Arc<[usize]>> {
        if let Some(r) = self.inherited_defaults_memo.get(&m) {
            return r.clone();
        }
        let r = self.compute_inherited(m);
        self.inherited_defaults_memo.insert(m, r.clone());
        r
    }

    fn compute_inherited(&mut self, m: SymId) -> Option<Arc<[usize]>> {
        let sig = self.sig_arc(m);
        let own: Vec<bool> = sig.clauses.iter().flat_map(|c| c.params.iter()).map(|p| p.has_default).collect();
        let found: Vec<usize> = (0..own.len()).filter(|&i| !own[i] && self.default_declarer(m, i).is_some_and(|d| d != m)).collect();
        (!found.is_empty()).then(|| found.into())
    }

    /// The memo's invariant: its answers are functions of the class hierarchy's signatures (whether a parameter has a
    /// default, the members and their modifiers, the parents), which src/shape.rs compares, so an edit that could
    /// change one takes the full path (a fresh memo) and an incremental retype never meets a changed answer. No clear
    /// is made there; builds with debug assertions check each kept answer against a recomputation at the retype's end.
    #[cfg(debug_assertions)]
    pub(super) fn assert_inherited_defaults_kept(&mut self) {
        let kept: Vec<(SymId, Option<Arc<[usize]>>)> = self.inherited_defaults_memo.iter().map(|(&k, v)| (k, v.clone())).collect();
        for (sym, answer) in kept {
            let fresh = match self.syms.alternatives(sym).map(|a| a.to_vec()) {
                Some(alts) => alts.into_iter().any(|a| self.compute_inherited(a).is_some()).then(|| Arc::from(Vec::<usize>::new())),
                None => self.compute_inherited(sym),
            };
            assert_eq!(answer, fresh, "inherited_defaults_memo: a kept answer for {} differs from its recomputation after an incremental retype", self.name_str(self.syms.sym(sym).name));
        }
    }

    /// dotty's `hasDefaultParams` over the overridden members (SymDenotations.scala 1003-1012) for an alternative's
    /// applicability: a missing argument applies where `findDefaultGetter(fn, n, testOnly = true)` finds a getter
    /// (Applications.scala 494, 2620-2622), which an override without a default of its own inherits from the member
    /// it overrides. Each parameter of a member alternative with no default of its own has one where `default_declarer`
    /// finds the overridden member declaring it, the declarer the call's getter is then taken from. A constructor's
    /// alternative inherits none. The definition's check ("two or more overloaded variants have default
    /// arguments", `check_single_default`) asks the same of each declaration.
    fn inherit_defaults(&mut self, alt: &mut Alt) {
        if alt.ctor.is_some() {
            return;
        }
        let Some(inherited) = self.inherited_of(alt.sym) else { return };
        let mut sig = (*alt.sig).clone();
        for (k, p) in sig.clauses.iter_mut().flat_map(|c| c.params.iter_mut()).enumerate() {
            if inherited.contains(&k) {
                p.has_default = true;
            }
        }
        alt.sig = Arc::new(sig);
    }

    /// Each alternative's signature as the receiver sees it, the receiver chain's outer
    /// instances for the `this` of the classes enclosing an inner class's member included, as
    /// dotty's alternatives are `TermRef`s of the prefix whose infos are seen from it: what a
    /// single member's application does (`apply_method_in_now`), here before the arguments are
    /// tried against them. A prefix that names the owner's parameters goes in as the stand-in
    /// the owner's substitution replaces (`prefix_stand_in`).
    fn see_alternatives_from(&mut self, alts: &mut [Alt], recv: TExprId, recv_ty: TypeId) {
        for alt in alts.iter_mut().filter(|a| a.ctor.is_none()) {
            let Some(prefix) = self.dependent_prefix(alt.sym, recv, recv_ty) else { continue };
            let inserted = match self.prefix_stand_in(prefix, &alt.owner_subst) {
                Some((param, entry)) => {
                    alt.owner_subst.push(entry);
                    param
                }
                None => prefix,
            };
            let mut sig = self.sig_seen_as(alt.sig.clone(), prefix, inserted, alt.sym);
            if self.member_of_inner_class(alt.sym) {
                self.note_outer_prefix(alt.sym, recv);
                if let Some(steps) = self.outer_prefixes.get(&recv).cloned() {
                    sig = steps.into_iter().fold(sig, |sig, (outer, path)| self.sig_seen_from_outer(sig, path, outer));
                }
                sig = self.sig_seen_from_enclosing(sig);
            }
            alt.sig = sig;
        }
    }

    /// The alternative of the member set `set` of `recv_ty` that the argument lists select, with
    /// its owner's type arguments, chosen without applying it: dotty types a structural call
    /// before `addClassOfs` looks at the method its selection resolved to.
    pub(super) fn selected_alternative(&mut self, set: SymId, recv_ty: TypeId, lists: &mut Vec<ArgList>) -> Option<(SymId, Subst)> {
        let alts = self.alternatives_of(set, Some(recv_ty), None);
        let i = if alts.len() == 1 {
            0
        } else {
            let outer_base = std::mem::replace(&mut self.app_base, self.tvars.len() as u32);
            let mut infos = Vec::new();
            let spans_mark = self.overload_arg_spans.len();
            let choice = self.resolve_overloaded(&alts, None, lists, &mut infos, None, false, true, None);
            self.overload_arg_spans.truncate(spans_mark);
            self.app_base = outer_base;
            choice.ok()?
        };
        Some((alts[i].sym, alts[i].owner_subst.clone()))
    }

    /// Applies the alternative of `set` that the call means.
    #[inline(never)]
    pub(super) fn apply_overloaded(
        &mut self,
        recv: Option<TExprId>,
        recv_ty: Option<TypeId>,
        set: SymId,
        targs: Option<ListRef>,
        lists: Vec<ArgList>,
        span: Span,
        expected: Option<TypeId>,
    ) -> (TExprId, TypeId) {
        // `apply(..)` written bare inside a case class's companion: the class's synthetic `apply`
        // is among the alternatives, as for `C.apply(..)` (`Desugar.classDef` adds it to the
        // companion beside the ones written there).
        let ctor = match recv_ty {
            Some(t) if self.syms.sym(set).name == names::APPLY => self.constructor_next_to_apply(t),
            _ => None,
        };
        match self.try_overloaded(recv, recv_ty, set, ctor, false, targs, lists, span, expected) {
            Ok(r) => r,
            Err(failed) => self.report_unresolved(failed, span),
        }
    }

    pub(super) fn report_unresolved(&mut self, failed: Unresolved, span: Span) -> (TExprId, TypeId) {
        if failed.dependent {
            self.dependent_error(span, failed.msg);
        } else {
            self.error(span, failed.msg);
        }
        self.type_args_for_errors(&failed.lists);
        (self.prog.add(TExpr::Unit), ERROR)
    }

    /// Like `apply_overloaded`, but hands the arguments back with the message when no
    /// alternative is meant, so that the caller can try something else first.
    #[inline(never)]
    pub(super) fn try_overloaded(
        &mut self,
        recv: Option<TExprId>,
        recv_ty: Option<TypeId>,
        set: SymId,
        ctor: Option<ClassId>,
        strict: bool,
        targs: Option<ListRef>,
        lists: Vec<ArgList>,
        span: Span,
        expected: Option<TypeId>,
    ) -> Result<(TExprId, TypeId), Unresolved> {
        let outer_base = std::mem::replace(&mut self.app_base, self.tvars.len() as u32);
        let first_var = self.tvars.len();
        let spans_mark = self.overload_arg_spans.len();
        let mut alts = self.alternatives_of(set, recv_ty, ctor);
        // The `apply` a pickle's synthesized companion declares is the constructor standing here,
        // as a creator application of the program's own is typed (`new`).
        if ctor.is_some() {
            if let Some(l) = self.loaded.as_ref() {
                if alts.iter().any(|a| a.ctor.is_some()) {
                    alts.retain(|a| a.ctor.is_some() || !l.synthetic_members.contains_key(&a.sym));
                }
            }
        }
        if let (Some(r), Some(rt)) = (recv, recv_ty) {
            self.see_alternatives_from(&mut alts, r, rt);
        }
        // An alternative whose header the parser could not complete is no candidate while a
        // complete one is.
        let incomplete = |t: &Self, a: &Alt| a.ctor.is_none() && t.syms.sym(a.sym).mods & crate::ast::mods::INCOMPLETE != 0;
        // A set whose every alternative is incomplete is one incomplete method: its arguments
        // are typed on their own and the application has the error type, before any narrowing.
        if self.recovered && !alts.is_empty() && alts.iter().all(|a| incomplete(self, a)) {
            self.app_base = outer_base;
            self.type_args_for_errors(&lists);
            return Ok((self.prog.add(TExpr::Unit), ERROR));
        }
        let left_out = self.recovered && alts.iter().any(|a| incomplete(self, a)) && alts.iter().any(|a| !incomplete(self, a));
        if left_out {
            alts.retain(|a| !incomplete(self, a));
        }
        // A lone complete alternative still has to take the arguments, or the one left out
        // is meant.
        let strict = strict || left_out;
        // Explicit type arguments keep the alternatives with that many type parameters, as
        // scalac narrows the set before typing the arguments: `Array[Byte](71, 73)` is the
        // generic `apply`, whose parameter type then types the literals.
        if let Some(l) = targs {
            let n = self.cur_ast().ty_list(l).len();
            if alts.iter().filter(|a| a.sig.tparams.len() == n).count() > 0 {
                alts.retain(|a| a.sig.tparams.len() == n);
            } else if alts.iter().all(|a| a.ctor.is_none() && !a.sig.clauses.is_empty()) && self.written_targs(targs) {
                // None of the methods takes them: none applies (`resolveOverloaded` of a `PolyProto`, which
                // keeps the alternatives that `canInstantiate`), and the qualifier's adaptation has its turn.
                self.app_base = outer_base;
                return Err(self.type_arguments_unmatched(set, &alts, l, lists, left_out));
            }
        }
        // A using application keeps the methods whose clause is contextual (`resolveOverloaded` of an
        // `ApplyKind.Using` prototype); with none, no adaptation of the qualifier is tried.
        if lists.first().is_some_and(|l| l.using) && alts.iter().all(|a| a.ctor.is_none()) && !self.is_body_file(self.env.file) {
            let contextual = |a: &Alt| a.sig.clauses.first().is_some_and(|c| c.is_using || c.is_implicit);
            if !alts.iter().any(contextual) {
                self.app_base = outer_base;
                return Err(self.using_unmatched(set, &alts, lists, left_out));
            }
            alts.retain(contextual);
        }
        let mut lists = lists;
        // A library body carries the arguments scalac inferred for a using clause as a plain
        // list: an alternative with fewer plain clauses than the lists takes them as such.
        if self.is_body_file(self.env.file) {
            let plain = lists.iter().filter(|l| !l.using).count();
            for alt in &mut alts {
                if plain > alt.explicit_clauses().count() && alt.sig.clauses.iter().any(|c| c.is_using) {
                    let mut sig = (*alt.sig).clone();
                    for c in &mut sig.clauses {
                        c.is_using = false;
                    }
                    alt.sig = Arc::new(sig);
                }
            }
        }
        let mut infos: Vec<Option<ListInfo>> = Vec::new();
        // The arguments as written, whose types a failure records for signature help.
        let written: Option<Vec<Vec<ArgSrc>>> = self.index.is_some().then(|| lists.iter().map(|l| l.args.clone()).collect());
        let (diag_mark, match_mark) = (self.diags.items.len(), self.deferred_matches.len());
        let prof = self.prof(Kind::Overload, span, About::Sym(set));
        // The reference is the qualifier of a selection (`Selection`), unapplied.
        let selection = match (lists.is_empty() && expected.is_none()).then(|| self.selections.len().checked_sub(1)).flatten().and_then(|i| self.selection_at(i)) {
            Some(s) if s.span == span => Some(s.name),
            _ => None,
        };
        let choice = if targs.is_some() && alts.len() == 1 {
            Ok(0)
        } else {
            self.resolve_overloaded(&alts, targs, &mut lists, &mut infos, expected, strict, true, selection)
        };
        if let Some(p) = prof {
            self.profile.exit_counted(p, overload_outcome(&choice));
        }
        let result = match choice {
            Ok(i) => {
                let alt = &alts[i];
                self.pass_typed_literals(alt, targs, &mut lists, &infos);
                let retyped = self.pass_typed_lambdas(alt, &mut lists, &infos);
                let r = match alt.ctor {
                    // The constructor standing for the synthesized `apply` of a companion nested in
                    // a class: its creation through the companion's prefix, as the `apply` the
                    // overload is not makes it (`nested_companion_apply`).
                    Some(c) => match (recv, recv_ty.and_then(|t| self.class_of(t))) {
                        (Some(r), Some(m)) if self.syms.class(m).inner_object.is_some() && self.outer_class(c).is_some() => {
                            self.nested_companion_apply(r, recv_ty.unwrap(), m, c, false, targs, lists, span, expected)
                        }
                        _ => self.apply_companion_apply(c, targs, lists, span, expected),
                    },
                    None => {
                        self.check_access(alt.sym, None, span);
                        if let Some(r) = recv {
                            self.note_private_selection(alt.sym, r, false);
                        }
                        // A deferred inline alternative of a parameter's member: the arguments
                        // chose it on the declared type, the argument's class implements it.
                        let dispatched = match (recv, recv_ty) {
                            (Some(r), Some(rt)) => self.deferred_implementation(r, rt, alt.sym),
                            _ => None,
                        };
                        match self.value_alternative(recv, recv_ty, alt.sym) {
                            Some(callee) => self.apply_callee(callee, targs, lists, span, expected),
                            None if dispatched.is_some() => {
                                let (sym, owner_ty) = dispatched.unwrap();
                                let callee = self.member_callee_in(recv.unwrap(), recv_ty.unwrap(), Some(owner_ty), sym);
                                self.apply_callee(callee, targs, lists, span, expected)
                            }
                            None => {
                                let prefix = match (recv, recv_ty) {
                                    (Some(r), Some(rt)) => self.dependent_prefix(alt.sym, r, rt),
                                    _ => None,
                                };
                                if let (Some(_), Some(r)) = (prefix, recv) {
                                    self.note_outer_prefix(alt.sym, r);
                                }
                                self.selects_member(alt.sym);
                                let call = MethodCall { recv, sym: alt.sym, owner_subst: alt.owner_subst.clone(), ext_recv: None, prefix, refined: None };
                                // An intersection's alternative met with its match: its joint signature.
                                if let Some(info) = alt.info.clone() {
                                    self.joint_sig = Some((recv, alt.sym, info));
                                }
                                self.apply_method(call, None, targs, lists, span, expected, false).unwrap()
                            }
                        }
                    }
                };
                if retyped {
                    self.drop_repeated_diagnostics(diag_mark);
                    self.quiet_repeated_matches(match_mark);
                }
                Ok(r)
            }
            Err(failure) => {
                self.type_plain_args(&mut lists);
                if let Some(written) = written {
                    self.index_failed_args(&written, &lists);
                }
                let msg = self.overload_failure(set, &alts, &failure, &lists, &infos, expected, selection, &[]);
                Err(Unresolved { msg, lists, none_applicable: matches!(failure, Failure::NoneApplicable), dependent: left_out })
            }
        };
        self.settle_overload_vars(first_var, result.as_ref().ok().map(|&(_, ty)| ty));
        self.app_base = outer_base;
        self.overload_arg_spans.truncate(spans_mark);
        result
    }

    /// Variables of the arguments that were typed before an alternative was known belong to
    /// no application that would solve them. One that nothing constrains stays open where
    /// the result mentions it, for the enclosing application to settle, and so does one an
    /// interpolation left open (`open_vars`), bounded or not: its tree's type holds it
    /// nonvariantly, and dotty's `interpolateTypeVars` leaves it to the trees around, as the
    /// `R` of `Window(()).focus` that only the expected type of the chain fixes.
    fn settle_overload_vars(&mut self, first_var: usize, result: Option<TypeId>) {
        let mut in_result = Vec::new();
        if let Some(ty) = result {
            let ty = self.zonk(ty);
            self.collect_vars(ty, &mut in_result);
        }
        let left: FxMap<TVarId, ()> = if self.open_vars.last().is_some_and(|&w| self.tvars.made_since(w, first_var)) {
            let left_open = self.open_vars.iter().rposition(|&w| !self.tvars.made_since(w, first_var)).map_or(0, |i| i + 1);
            self.open_vars[left_open..].iter().map(|&w| (w, ())).collect()
        } else {
            Default::default()
        };
        for v in first_var..self.tvars.len() {
            let info = &self.tvars[v];
            let unconstrained = info.lower.is_empty() && info.upper.is_empty();
            if info.inst.is_some() || info.guide || (unconstrained && in_result.contains(&self.tvars.id(v))) {
                continue;
            }
            if !left.is_empty() && left.contains_key(&self.tvars.id(v)) {
                continue;
            }
            self.solve_var(self.tvars.id(v));
        }
    }

    /// `new C(args)` for a class with secondary constructors: the primary constructor, when it
    /// is accessible, and the secondaries are the alternatives.
    pub(super) fn construct_overloaded(
        &mut self,
        c: ClassId,
        primary: Option<(SymId, Arc<MethodSig>)>,
        secondaries: Vec<(SymId, Arc<MethodSig>)>,
        prefix: Option<TypeId>,
        targs: Option<ListRef>,
        lists: Vec<ArgList>,
        span: Span,
        expected: Option<TypeId>,
    ) -> (TExprId, TypeId) {
        let outer_base = std::mem::replace(&mut self.app_base, self.tvars.len() as u32);
        let first_var = self.tvars.len();
        let mut alts: Vec<Alt> = Vec::new();
        if let Some((sym, sig)) = &primary {
            alts.push(Alt { sym: *sym, sig: sig.clone(), owner_subst: Vec::new(), ctor: Some(c), info: None, denoted: None, refined: None });
        }
        for (s, sig) in secondaries {
            alts.push(Alt { sym: s, sig, owner_subst: Vec::new(), ctor: None, info: None, denoted: None, refined: None });
        }
        let mut lists = lists;
        let mut infos: Vec<Option<ListInfo>> = Vec::new();
        let (diag_mark, match_mark) = (self.diags.items.len(), self.deferred_matches.len());
        let prof = self.prof(Kind::Overload, span, alts.first().map_or(About::Class(c), |a| About::Sym(a.sym)));
        let spans_mark = self.overload_arg_spans.len();
        let choice = self.resolve_overloaded(&alts, targs, &mut lists, &mut infos, expected, false, true, None);
        if let Some(p) = prof {
            self.profile.exit_counted(p, overload_outcome(&choice));
        }
        let result = match choice {
            Ok(i) => {
                let alt = &alts[i];
                self.pass_typed_literals(alt, targs, &mut lists, &infos);
                let retyped = self.pass_typed_lambdas(alt, &mut lists, &infos);
                let r = match alt.ctor {
                    Some(_) => {
                        let call = MethodCall { recv: None, sym: SymId(u32::MAX), owner_subst: Vec::new(), ext_recv: None, prefix: None, refined: None };
                        self.apply_method(call, Some((c, alt.sig.clone(), prefix)), targs, lists, span, expected, false).unwrap()
                    }
                    None => {
                        // A secondary constructor the site may not call is no alternative (`creation_accessible`,
                        // asked before the resolution): the chosen one needs no check.
                        self.selects_member(alt.sym);
                        let call = MethodCall { recv: None, sym: alt.sym, owner_subst: Vec::new(), ext_recv: None, prefix: None, refined: None };
                        self.apply_method(call, None, targs, lists, span, expected, false).unwrap()
                    }
                };
                if retyped {
                    self.drop_repeated_diagnostics(diag_mark);
                    self.quiet_repeated_matches(match_mark);
                }
                r
            }
            Err(failure) => {
                self.type_plain_args(&mut lists);
                let first = alts.first().map_or(SymId(u32::MAX), |a| a.sym);
                let msg = self.overload_failure(first, &alts, &failure, &lists, &infos, expected, None, &[]);
                self.report_unresolved(Unresolved { msg, lists, none_applicable: false, dependent: false }, span)
            }
        };
        self.settle_overload_vars(first_var, Some(result.1));
        self.app_base = outer_base;
        self.overload_arg_spans.truncate(spans_mark);
        result
    }

    /// The alternative that `super.name(args)` means in the class `c`, when the classes behind
    /// it have methods of that name with different parameters; `None` when they are all one
    /// method, which the caller finds by its name.
    pub(super) fn super_alternative(
        &mut self,
        c: ClassId,
        bases: &[(ClassId, TypeId)],
        name: Name,
        targs: Option<ListRef>,
        lists: &mut Vec<ArgList>,
        expected: Option<TypeId>,
    ) -> Option<SymId> {
        if !self.syms.class(c).has_overloads {
            return None;
        }
        // One method per parameter list, the first in the linearisation.
        let mut distinct: Vec<(SymId, TypeId)> = Vec::new();
        let all_bases: Vec<(ClassId, TypeId)> = self.met_base_types(c);
        for &(b, bt) in bases {
            let mut k = 0;
            while let Some(m) = self.own_alternative(b, name, k) {
                k += 1;
                if self.syms.sym(m).kind != SymKind::Def || self.is_private(m) {
                    continue;
                }
                if !distinct.iter().any(|&(d, _)| self.same_parameters(c, &all_bases, d, m, bt)) {
                    distinct.push((m, bt));
                }
            }
        }
        if distinct.len() < 2 {
            return None;
        }
        let mut alts: Vec<Alt> = distinct
            .iter()
            .map(|&(sym, bt)| Alt { sym, sig: self.sig_arc(sym), owner_subst: self.owner_subst(bt), ctor: None, info: None, denoted: None, refined: None })
            .collect();
        for alt in alts.iter_mut() {
            self.inherit_defaults(alt);
        }
        let mut infos = Vec::new();
        let spans_mark = self.overload_arg_spans.len();
        let choice = self.resolve_overloaded(&alts, targs, lists, &mut infos, expected, false, false, None);
        self.overload_arg_spans.truncate(spans_mark);
        choice.ok().map(|i| alts[i].sym)
    }

    /// Which of several extension methods that take the receiver equally well a call means:
    /// to Scala they are overloaded methods whose first argument list is the receiver, so the
    /// argument lists that follow decide. `None` leaves the choice to the caller.
    /// The extractor of a pattern `Q(..)` among the `unapply` alternatives `set` of `Q`'s type
    /// `owner_ty` (declared or inherited) and, for a case class `C[Ts]`'s companion, the synthetic
    /// `unapply[Ts](x$1: C[Ts]): C[Ts]` dotty's `Desugar` declares there, as dotty's
    /// `trySelectUnapply` (Applications.scala) selects it: the whole set resolved as an
    /// application to the scrutinee's type, then to a wildcard argument, else the first attempt's
    /// failure, reported; a lone alternative whatever it takes. The synthetic one is an ordinary
    /// candidate, a member of the companion, unless withdrawn
    /// (`synthetic_unapply_retracted`).
    pub(super) fn select_unapply(&mut self, set: SymId, owner_ty: TypeId, synthetic: Option<(ClassId, Option<TypeId>)>, sty: TypeId, span: Span) -> Option<Unapply> {
        let syms: Vec<SymId> = self.syms.alternatives(set).map_or_else(|| vec![set], |a| a.to_vec());
        let owner_subst = self.owner_subst(owner_ty);
        // A member of a class nested in a class (a companion nested in a trait, `Ctor.unapply(t:
        // FoHier.this.Type[A])`) is seen from the enclosing instance, as `trySelectUnapply`
        // selects `unapply` on the qualifier and an application sees a member (`apply_method`).
        let mut alts: Vec<Alt> = syms
            .iter()
            .map(|&s| {
                let sig = self.sig_arc(s);
                let sig = if self.member_of_inner_class(s) { self.sig_seen_from_enclosing(sig) } else { sig };
                Alt { sym: s, sig, owner_subst: owner_subst.clone(), ctor: None, info: None, denoted: None, refined: None }
            })
            .collect();
        let mut synthetic_at = None;
        if let Some((c, prefix)) = synthetic.filter(|&(c, _)| !self.synthetic_unapply_retracted(c)) {
            // The `unapply` a pickle's synthesized companion declares is the one standing here.
            if let Some(l) = self.loaded.as_ref() {
                alts.retain(|a| !l.synthetic_members.contains_key(&a.sym));
            }
            let (sym, sig) = self.synthetic_unapply(c);
            let sig = match prefix {
                Some(p) => self.synthetic_unapply_through(sig, p, c),
                None => sig,
            };
            // Among the companion's own declarations, after them, before what it inherits.
            let own = self.syms.sym(sym).owner;
            let at = alts.iter().rposition(|a| self.syms.sym(a.sym).owner == own).map_or(0, |i| i + 1);
            synthetic_at = Some(at);
            alts.insert(at, Alt { sym, sig, owner_subst: Vec::new(), ctor: None, info: None, denoted: None, refined: None });
        }
        let choose = |i: usize| if Some(i) == synthetic_at { Unapply::Synthetic } else { Unapply::Method(alts[i].sym) };
        if alts.len() == 1 {
            return Some(choose(0));
        }
        let mut first_failure = None;
        for arg in [sty, NOTHING] {
            let mark = self.snapshot();
            let reported = self.diags.items.len();
            let dummy = self.prog.add(TExpr::Unit);
            self.prog.set_type(dummy, arg);
            let mut lists = vec![ArgList { args: vec![ArgSrc::Typed(dummy, arg)], using: false, span, fun: ArgList::NO_FUN }];
            let spans_mark = self.overload_arg_spans.len();
            let choice = self.resolve_overloaded(&alts, None, &mut lists, &mut Vec::new(), None, true, false, None);
            self.overload_arg_spans.truncate(spans_mark);
            self.drop_reported_since(reported);
            self.rollback(&mark);
            match choice {
                Ok(i) => return Some(choose(i)),
                Err(f) => {
                    first_failure.get_or_insert(f);
                }
            }
        }
        let failure = first_failure.unwrap_or(Failure::NoneApplicable);
        let dummy = self.prog.add(TExpr::Unit);
        let lists = vec![ArgList { args: vec![ArgSrc::Typed(dummy, sty)], using: false, span, fun: ArgList::NO_FUN }];
        let msg = self.overload_failure(set, &alts, &failure, &lists, &[], None, None, &[]);
        self.error(span, msg);
        None
    }

    /// The synthetic `unapply[Ts](x$1: C[Ts]): C[Ts]` of the case class `c`'s companion, as a
    /// symbol of its own (outside the companion's table) that overloading resolution ranks as the
    /// companion's member, its owner (`compareWithTypes` counts it); its span is the class's, so
    /// that a failure lists it after the companion's own, as scalac does. It is made where it is
    /// asked: no tree keeps it, and a worker's own records take other ids at the merge, which
    /// the writer reads after.
    fn synthetic_unapply(&mut self, c: ClassId) -> (SymId, Arc<MethodSig>) {
        self.settle_class(c);
        let info = self.syms.class(c);
        let (tparams, file, span) = (info.tparams.clone(), info.file, info.span);
        let owner = info.companion.map_or(Owner::Local, Owner::Class);
        let self_ty = self.syms.this_type(c);
        let name = self.interner.intern("x$1");
        let param = self.syms.new_sym(name, SymKind::Param, 0, Owner::Local, file, None, span);
        let psig = self.value_sig(self_ty);
        self.syms.sym_mut(param).sig = Some(psig);
        let clause = ClauseSig { params: vec![ParamSig { name, ty: self_ty, by_name: false, repeated: false, has_default: false, sym: param }], is_using: false, is_implicit: false };
        let sig = Arc::new(MethodSig { tparams, clauses: vec![clause], ret: self_ty, declared: crate::tir::NO_TYPE });
        let sym = self.syms.new_sym(names::UNAPPLY, SymKind::Def, 0, owner, file, None, span);
        {
            let mut s = self.syms.sym_mut(sym);
            s.sig = Some(sig.clone());
            s.state().done_fresh();
        }
        (sym, sig)
    }

    /// The synthetic `unapply` of the case class `c` selected on its companion through `prefix`
    /// (`Use.this.Product.Extraction`): the companion's member seen from the qualifier
    /// (`asSeenFrom`), `C[Ts]` through the prefix, as the constructor of `prefix.C` sees its
    /// own (`ctor_sig_through`, `nested_type`).
    fn synthetic_unapply_through(&mut self, sig: Arc<MethodSig>, prefix: TypeId, c: ClassId) -> Arc<MethodSig> {
        let mut seen = (*self.ctor_sig_through(sig, prefix, c)).clone();
        for p in seen.clauses.iter_mut().flat_map(|cl| cl.params.iter_mut()) {
            if matches!(self.types.get(p.ty), Type::Class(k, _) if k == c) {
                p.ty = self.nested_type(prefix, p.ty);
            }
        }
        if matches!(self.types.get(seen.ret), Type::Class(k, _) if k == c) {
            seen.ret = self.nested_type(prefix, seen.ret);
        }
        Arc::new(seen)
    }

    /// Whether the synthetic extractor of the case class `c` (`unapply`, `unapplySeq` for a
    /// repeated last parameter) is withdrawn, as dotty's `Namer.invalidateIfClashingSynthetic`
    /// withdraws it: its companion declares one of the name whose signature matches it
    /// (`matchesLoosely`), or inherits a concrete one that matches it as seen from the
    /// companion (`matches`). The typer's patterns, the TASTy writer and the JVM backend read
    /// this one decision.
    pub(crate) fn synthetic_unapply_retracted(&mut self, c: ClassId) -> bool {
        if let Some(&r) = self.retracted_unapplies.get(&c) {
            return r;
        }
        // A companion with no candidate of the name, the usual case, is asked again as cheaply as
        // it is looked up: only the comparison of signatures is kept.
        let Some(r) = self.synthetic_unapply_clashes(c) else { return false };
        self.retracted_unapplies.insert(c, r);
        r
    }

    /// The `unapply` a library's companion declares with the synthetic one's signature (a Scala 2
    /// case class's, whose result is an `Option`), which a pattern taking the synthetic extractor
    /// names; `None` where the companion has none (the loader leaves out what Scala 3
    /// synthesizes, the identity).
    pub(crate) fn declared_synthetic_unapply(&mut self, c: ClassId) -> Option<SymId> {
        let companion = self.syms.class(c).companion?;
        self.complete_class(companion);
        let &s = self.syms.class(companion).members.get(&names::UNAPPLY)?;
        let alts: Vec<SymId> = self.syms.alternatives(s).map_or_else(|| vec![s], |a| a.to_vec());
        let (_, sig) = self.synthetic_unapply(c);
        alts.into_iter().find(|&m| {
            let alt = Alt { sym: m, sig: self.sig_arc(m), owner_subst: Vec::new(), ctor: None, info: None, denoted: None, refined: None };
            self.syms.sym(m).owner == Owner::Class(companion) && self.matches_loosely(&alt, &sig)
        })
    }

    fn synthetic_unapply_clashes(&mut self, c: ClassId) -> Option<bool> {
        self.settle_class(c);
        let companion = self.syms.class(c).companion?;
        // The companion the typer made declares no extractor and inherits none.
        if self.syms.class(companion).made_companion && self.syms.class(companion).def.is_none() {
            return None;
        }
        self.complete_class(companion);
        let repeated = self.syms.class(c).info.ctor.first().and_then(|cl| cl.params.last()).map_or(false, |p| p.repeated);
        let name = if repeated { names::UNAPPLY_SEQ } else { names::UNAPPLY };
        let alternatives = |t: &Self, s: SymId| t.syms.alternatives(s).map_or_else(|| vec![s], |a| a.to_vec());
        let mut candidates: Vec<(SymId, Subst)> = Vec::new();
        if let Some(&s) = self.syms.class(companion).members.get(&name) {
            for m in alternatives(self, s) {
                if self.syms.sym(m).owner == Owner::Class(companion) && self.syms.sym(m).kind == SymKind::Def {
                    candidates.push((m, Vec::new()));
                }
            }
        }
        let bases: Vec<(ClassId, TypeId)> = self.met_base_types(companion).into_iter().skip(1).collect();
        for (b, bt) in bases {
            let Some(&s) = self.syms.class(b).members.get(&name) else { continue };
            for m in alternatives(self, s) {
                if self.syms.sym(m).owner == Owner::Class(b) && self.syms.sym(m).kind == SymKind::Def && !self.is_abstract_member(m) {
                    candidates.push((m, self.owner_subst(bt)));
                }
            }
        }
        if candidates.is_empty() {
            return None;
        }
        let (_, sig) = self.synthetic_unapply(c);
        Some(candidates.into_iter().any(|(m, owner_subst)| {
            let alt = Alt { sym: m, sig: self.sig_arc(m), owner_subst, ctor: None, info: None, denoted: None, refined: None };
            self.matches_loosely(&alt, &sig)
        }))
    }

    /// Whether the alternative's signature matches the method signature `sig` (its result
    /// aside), dotty's `matches` through `TypeComparer.matchingMethodParams`: as many type
    /// parameters, as many clauses, each parameter's type the same once the type parameters are
    /// renamed, a by-name or repeated one's mode part of its type; implicitness is ignored.
    fn matches_loosely(&mut self, alt: &Alt, sig: &MethodSig) -> bool {
        if alt.sig.tparams.len() != sig.tparams.len() || alt.sig.clauses.len() != sig.clauses.len() {
            return false;
        }
        let mut renaming = alt.owner_subst.clone();
        renaming.extend(alt.sig.tparams.iter().zip(&sig.tparams).map(|(&p, &q)| (p, self.types.param(q))));
        alt.sig.clauses.iter().zip(&sig.clauses).all(|(a, b)| {
            a.params.len() == b.params.len()
                && a.params.iter().zip(&b.params).all(|(p, q)| {
                    if p.by_name != q.by_name || p.repeated != q.repeated {
                        return false;
                    }
                    let pt = self.types.subst(p.ty, &renaming);
                    pt == q.ty || {
                        let mark = self.snapshot();
                        let same = self.is_sub(pt, q.ty) && self.is_sub(q.ty, pt);
                        self.rollback(&mark);
                        same
                    }
                })
        })
    }

    pub(super) fn pick_by_arguments(
        &mut self,
        calls: &[MethodCall],
        recv: TExprId,
        recv_ty: TypeId,
        lists: &mut Vec<ArgList>,
        expected: Option<TypeId>,
    ) -> Option<usize> {
        self.resolve_extension_overload(calls, None, recv, recv_ty, lists, expected).ok()
    }

    /// The one of same-named extensions of an instance that the receiver, as the first list,
    /// and the lists after it choose, with the call's explicit type arguments, as scalac's
    /// `resolveOverloaded` chooses among the alternatives on the arguments typed alone; where
    /// none or several apply, its E134 or E051.
    pub(super) fn resolve_extension_overload(
        &mut self,
        calls: &[MethodCall],
        targs: Option<ListRef>,
        recv: TExprId,
        recv_ty: TypeId,
        lists: &mut Vec<ArgList>,
        expected: Option<TypeId>,
    ) -> Result<usize, String> {
        let alts: Vec<Alt> = calls
            .iter()
            .map(|call| Alt { sym: call.sym, sig: self.sig_arc(call.sym), owner_subst: call.owner_subst.clone(), ctor: None, info: None, denoted: None, refined: None })
            .collect();
        let span = lists.first().map_or(Span::default(), |l| l.span);
        lists.insert(0, ArgList { args: vec![ArgSrc::Typed(recv, recv_ty)], using: false, span, fun: ArgList::NO_FUN });
        let mut infos = Vec::new();
        let spans_mark = self.overload_arg_spans.len();
        let choice = self.resolve_overloaded(&alts, targs, lists, &mut infos, expected, false, false, None);
        self.overload_arg_spans.truncate(spans_mark);
        let result = match choice {
            Ok(i) => Ok(i),
            Err(failure) => {
                self.type_plain_args(lists);
                let set = alts[0].sym;
                Err(self.overload_failure(set, &alts, &failure, lists, &infos, expected, None, &[]))
            }
        };
        lists.remove(0);
        result
    }

    /// The alternative the lists choose (`resolve_choice`); in an index session the names of its
    /// arguments a candidate takes a function of are recorded then, for the candidates that
    /// remain on every way out: the one chosen, those left ambiguous, or where none applies any
    /// that took one (`ListInfo::function_names`), so that a later list eliminating a candidate
    /// takes back what an earlier list's argument would have recorded for it.
    #[allow(clippy::too_many_arguments)]
    fn resolve_overloaded(
        &mut self,
        alts: &[Alt],
        targs: Option<ListRef>,
        lists: &mut Vec<ArgList>,
        infos: &mut Vec<Option<ListInfo>>,
        expected: Option<TypeId>,
        strict: bool,
        open: bool,
        selection: Option<Name>,
    ) -> Result<usize, Failure> {
        let choice = self.resolve_choice(alts, targs, lists, infos, expected, strict, open, selection);
        if self.index.is_some() {
            let remaining: Option<&[usize]> = match &choice {
                Ok(i) => Some(std::slice::from_ref(i)),
                Err(Failure::Ambiguous(best)) => Some(best),
                Err(Failure::NoneApplicable) => None,
            };
            for info in infos.iter_mut().flatten() {
                for (name, te, takers) in std::mem::take(&mut info.function_names) {
                    if remaining.map_or(true, |r| takers.iter().any(|t| r.contains(t))) {
                        self.index_function_name(name, te);
                    }
                }
            }
        }
        choice
    }

    #[allow(clippy::too_many_arguments)]
    fn resolve_choice(
        &mut self,
        alts: &[Alt],
        targs: Option<ListRef>,
        lists: &mut Vec<ArgList>,
        infos: &mut Vec<Option<ListInfo>>,
        expected: Option<TypeId>,
        strict: bool,
        open: bool,
        selection: Option<Name>,
    ) -> Result<usize, Failure> {
        let mut cands: Vec<usize> = (0..alts.len()).collect();
        let explicit: Vec<TypeId> = match targs {
            Some(l) => {
                let ids = self.cur_ast().ty_list(l).to_vec();
                ids.iter().map(|&t| self.resolve_type_ctor(t)).collect()
            }
            None => Vec::new(),
        };
        if !explicit.is_empty() {
            let fitting: Vec<usize> =
                cands.iter().copied().filter(|&i| alts[i].sig.tparams.len() == explicit.len()).collect();
            if !fitting.is_empty() {
                cands = fitting;
            }
            // dotc: among several that take the type arguments, those whose bounds they meet.
            if cands.len() > 1 {
                let within: Vec<usize> = cands.iter().copied().filter(|&i| self.within_bounds(&alts[i], &explicit)).collect();
                if !within.is_empty() {
                    cands = within;
                }
            }
        }
        infos.clear();
        infos.resize_with(lists.len(), || None);
        let explicit_lists: Vec<usize> = (0..lists.len()).filter(|&i| !lists[i].using).collect();
        // The `using` lists written before every explicit one narrow the alternatives first, as dotty's
        // `resolve` takes the first list whatever its kind (Applications.scala 2459).
        let leading: Vec<usize> = (0..lists.len()).take_while(|&i| lists[i].using).collect();
        let mut narrowed_by_leading = false;
        if cands.len() > 1 && !leading.is_empty() && !self.is_body_file(self.env.file) {
            for (j, &ui) in leading.iter().enumerate() {
                let Some(narrowed) = self.narrow_by_using_list(alts, &cands, None, j, &lists[ui], &explicit) else { break };
                narrowed_by_leading = true;
                cands = narrowed;
                if cands.len() <= 1 || !self.using_lists_alike(alts, &cands, None, j) {
                    break;
                }
            }
        }
        if narrowed_by_leading {
            match cands.as_slice() {
                [] => return Err(Failure::NoneApplicable),
                [one] if explicit_lists.is_empty() => return Ok(*one),
                // Several left by the only lists, `using` ones: the most specific, then those that declare no
                // default arguments (`resolveOverloaded1`'s `noDefaults`, Applications.scala 2752).
                _ if explicit_lists.is_empty() => {
                    let best = self.narrow_most_specific(alts, cands.clone(), &explicit, None);
                    if let [one] = best.as_slice() {
                        return Ok(*one);
                    }
                    let no_defaults: Vec<usize> = best.iter().copied().filter(|&i| !alts[i].has_defaults()).collect();
                    if let [one] = no_defaults.as_slice() {
                        return Ok(*one);
                    }
                }
                _ => {}
            }
        }
        if explicit_lists.is_empty() {
            if let Some(name) = selection {
                return self.resolve_selected(alts, &cands, &explicit, name);
            }
            let mut compatible = self.narrow_by_expected(alts, &cands, &explicit, expected);
            if compatible.is_empty() {
                compatible = self.narrow_by_function_params(alts, &cands, &explicit, expected);
            }
            // dotc's `tryParameterless`: where no alternative or no single one fits, a reference
            // without arguments means the one that takes none, or else one declared with `()`.
            return self.pick(alts, compatible, &explicit).or_else(|failure| {
                let parameterless: Vec<usize> =
                    (0..alts.len()).filter(|&i| alts[i].sig.clauses.is_empty() && alts[i].sig.tparams.is_empty()).collect();
                let empty_parens = (0..alts.len()).find(|&i| matches!(alts[i].sig.clauses.as_slice(), [c] if !c.is_using && c.params.is_empty()));
                match (parameterless.as_slice(), empty_parens) {
                    ([one], _) => Ok(*one),
                    (_, Some(i)) => Ok(i),
                    _ => Err(failure),
                }
            });
        }
        let mut applicable = cands;
        for (k, &li) in explicit_lists.iter().enumerate() {
            // dotty re-resolves by the expected result only where no written list follows: a following list makes the
            // result a FunProto, which resultConforms accepts (Applications.scala 2425-2434, adaptByResult 2448-2462).
            let last_list = li + 1 == lists.len();
            let shapes = self.arg_shapes(&lists[li]);
            // A function literal of several parameters stands for one that takes a tuple only
            // where no alternative takes a function of that many. dotc's first pass leaves out
            // implicits (`resolveOverloaded`, Applications.scala 2474) and with them the SAM
            // conversion of a function literal to a partial function (`argOK` 1053), which a
            // `{ case ... }` literal does not need: another literal fits a `PartialFunction`
            // only in the second pass, where the first found no alternative, so that
            // `foo(x => x match { .. })` beside `foo(f: Int => Int)` is the total function.
            let cands = std::mem::take(&mut applicable);
            let mut fitting: Vec<usize> = Vec::new();
            let (mut partial, mut untupled) = (false, false);
            'passes: for p in [false, true] {
                for u in [false, true] {
                    fitting = cands.iter().copied().filter(|&i| self.shape_fits(&alts[i], k, &shapes, u, p)).collect();
                    if !fitting.is_empty() {
                        (partial, untupled) = (p, u);
                        break 'passes;
                    }
                }
            }
            if fitting.len() <= 1 && !(strict && fitting.len() == 1) {
                let kept = match (fitting.first(), partial) {
                    (Some(_), false) => self.kept_from_partial(alts, &cands, &fitting, k, &shapes),
                    _ => Vec::new(),
                };
                infos[li] = Some(ListInfo { types: vec![None; shapes.len()], literals: Vec::new(), lambdas: vec![None; shapes.len()], shapes, function_names: Vec::new() });
                return match fitting.first() {
                    Some(&i) if kept.is_empty() || !last_list => Ok(i),
                    Some(&i) => {
                        let mut pool = kept;
                        pool.push(i);
                        Ok(self.adapt_by_result(alts, i, &pool, &explicit, explicit_lists.len(), expected))
                    }
                    None if k == 0 => self.tupled_alternative(alts, &cands, &lists[li], &explicit),
                    None => Err(Failure::NoneApplicable),
                };
            }
            infos[li] = Some(self.pretype_args(alts, &fitting, k, &mut lists[li], shapes, open, &explicit));
            if self.profile.on {
                self.profile.fitting = fitting.len() as u32;
            }
            let upto: Vec<&ListInfo> = explicit_lists[..=k].iter().map(|&l| infos[l].as_ref().unwrap()).collect();
            let filter_applicable = |t: &mut Self, cands: &[usize]| -> Vec<usize> {
                cands
                    .iter()
                    .copied()
                    .filter(|&i| {
                        let mark = t.snapshot();
                        let ok = t.is_applicable(&alts[i], &explicit, &upto);
                        t.rollback(&mark);
                        ok
                    })
                    .collect()
            };
            applicable = filter_applicable(self, &fitting);
            // As dotc, a second round with implicit conversions where no alternative applies,
            // and with the partial functions the first pass kept a function literal from.
            let widened = applicable.is_empty() && !partial && {
                let shapes = &upto[k].shapes;
                let wider: Vec<usize> = cands.iter().copied().filter(|&i| self.shape_fits(&alts[i], k, shapes, untupled, true)).collect();
                let more = wider.len() > fitting.len();
                fitting = wider;
                more
            };
            if applicable.is_empty() && (!self.view_compat || widened) {
                let prof = self.prof(Kind::Retry, lists[li].span, About::Sym(alts[fitting[0]].sym));
                let outer = std::mem::replace(&mut self.view_compat, true);
                applicable = filter_applicable(self, &fitting);
                self.view_compat = outer;
                if let Some(p) = prof {
                    self.profile.exit(p, if applicable.is_empty() { Outcome::NotFound } else { Outcome::Found });
                }
            }
            if self.profile.on {
                self.profile.applicable = applicable.len() as u32;
            }
            if applicable.is_empty() {
                return Err(Failure::NoneApplicable);
            }
            let mut best = self.narrow_most_specific(alts, applicable.clone(), &explicit, Some(k));
            if best.len() == 1 {
                if !last_list {
                    return Ok(best[0]);
                }
                let mut pool = applicable.clone();
                if !partial && !widened {
                    let kept = self.kept_from_partial(alts, &cands, &fitting, k, &upto[k].shapes);
                    pool.extend(kept);
                }
                return Ok(self.adapt_by_result(alts, best[0], &pool, &explicit, explicit_lists.len(), expected));
            }
            // Several left: the `using` lists written next narrow the applicable ones, as dotty resolves the
            // candidates again against the next list (`resolveMapped` with the deepened prototype,
            // Applications.scala 2731), a `using` list among them; an explicit list that left one
            // alternative has chosen it, whose short `using` list its givens complete.
            let following: Vec<usize> = (li + 1..lists.len()).take_while(|&x| lists[x].using).collect();
            if !following.is_empty() && !self.is_body_file(self.env.file) {
                let mut narrowed = applicable.clone();
                for (j, &ui) in following.iter().enumerate() {
                    let Some(next) = self.narrow_by_using_list(alts, &narrowed, Some(k), j, &lists[ui], &explicit) else { break };
                    narrowed = next;
                    if narrowed.len() <= 1 || !self.using_lists_alike(alts, &narrowed, Some(k), j) {
                        break;
                    }
                }
                match narrowed.as_slice() {
                    [] => return Err(Failure::NoneApplicable),
                    [one] => return Ok(*one),
                    _ => {
                        let kept: Vec<usize> = best.iter().copied().filter(|i| narrowed.contains(i)).collect();
                        best = if kept.is_empty() { narrowed.clone() } else { kept };
                        applicable = narrowed;
                    }
                }
            }
            if k + 1 == explicit_lists.len() {
                return self.break_tie(alts, best, &applicable, &explicit, &upto, expected);
            }
        }
        unreachable!()
    }

    /// Whether the clauses the `j`th `using` list after explicit list `k` takes in each of `cands` declare the same
    /// parameter types. Dotty narrows by one list, takes the most specific of the applicable alternatives, and goes on
    /// to the next list only where several remain (`resolveOverloaded1`, Applications.scala 2729-2745); here the next
    /// list narrows only where this one cannot tell them apart, and otherwise the choice is left to the most specific
    /// of the explicit lists and the tie-breaks, which refuse where they cannot choose.
    fn using_lists_alike(&self, alts: &[Alt], cands: &[usize], k: Option<usize>, j: usize) -> bool {
        let tys = |i: usize| alts[i].using_clause_after(k, j).map(|c| c.params.iter().map(|p| p.ty).collect::<Vec<_>>());
        let first = tys(cands[0]);
        first.is_some() && cands[1..].iter().all(|&i| tys(i) == first)
    }

    /// The alternatives of `cands` a written `using` list applies to (dotty's `resolveOverloaded1` against a
    /// `using` prototype): those whose clause it takes is a using or implicit one (`Alt::using_clause_after`),
    /// that its arguments fit by number and names, a default filling a parameter and a given not
    /// (`narrowBySize`'s `sizeFits`), and whose parameters the arguments' types conform to (`narrowByTrees`),
    /// each argument typed once on its own; an argument that cannot be typed so tells nothing. None for a list that
    /// narrows nothing, one `limit_using_search` marked or one in a macro's splice code (`typing_splice_code`, whose
    /// call takes its arguments as written): every scan of alternatives (the leading lists', a following list's, a
    /// creation's, a parent call's, a self call's) leaves its alternatives to master's resolution then.
    fn narrow_by_using_list(&mut self, alts: &[Alt], cands: &[usize], k: Option<usize>, j: usize, list: &ArgList, explicit: &[TypeId]) -> Option<Vec<usize>> {
        if list.fun.is_search_limited() || self.typing_splice_code {
            return None;
        }
        let shapes = self.arg_shapes(list);
        let sized: Vec<usize> = cands
            .iter()
            .copied()
            .filter(|&i| alts[i].using_clause_after(k, j).is_some_and(|cl| Self::map_args(&self.syms, cl, &shapes).is_some()))
            .collect();
        if sized.len() <= 1 {
            return Some(sized);
        }
        let ast = self.cur_ast();
        // Typed ahead only where the typing makes nothing it keeps (no class of a body, no function literal),
        // as `pretypeArgs` leaves what needs its formal; the application types the arguments again.
        fn simple(ast: &crate::ast::Ast, e: crate::ast::ExprId) -> bool {
            let list_simple = |l: ListRef| ast.expr_list(l).iter().all(|&a| simple(ast, a));
            match ast.expr(e) {
                Expr::IntLit(_) | Expr::Number(_) | Expr::LongLit(_) | Expr::DoubleLit(_) | Expr::DecimalLit(_) | Expr::FloatLit(_) | Expr::BoolLit(_) | Expr::CharLit(_) | Expr::StringLit(_) | Expr::UnitLit => true,
                Expr::Ident(_) | Expr::This => true,
                Expr::Select(r, _) => simple(ast, r),
                Expr::Apply(f, args) | Expr::UsingApply(f, args) => simple(ast, f) && list_simple(args),
                Expr::TypeApply(f, _) => simple(ast, f),
                Expr::New(_, args) => list_simple(args),
                Expr::Parens(inner) | Expr::Typed(inner, _) | Expr::NamedArg(_, inner) => simple(ast, inner),
                _ => false,
            }
        }
        let values: Vec<Option<crate::ast::ExprId>> = list
            .args
            .iter()
            .map(|a| match a {
                ArgSrc::Ast(e) | ArgSrc::Hoisted(e) => Some(match ast.expr(*e) {
                    Expr::NamedArg(_, v) => v,
                    _ => *e,
                }),
                _ => None,
            })
            .collect();
        let mut types: Vec<Option<TypeId>> = Vec::with_capacity(values.len());
        for (a, v) in list.args.iter().zip(&values) {
            let plain = matches!(shapes[types.len()].shape, Shape::Plain) && v.is_some_and(|e| simple(&ast, e));
            let ty = match (a, v) {
                (ArgSrc::Typed(_, ty) | ArgSrc::Named(_, _, ty), _) => Some(*ty),
                (_, Some(e)) if plain => {
                    let mark = self.attempt();
                    let (_, ty) = self.type_expr(*e, None);
                    let failed = self.attempt_failed(&mark);
                    self.retract(mark);
                    (!failed && ty != ERROR).then_some(ty)
                }
                _ => None,
            };
            types.push(ty);
        }
        let typed: Vec<usize> = sized
            .iter()
            .copied()
            .filter(|&i| {
                let alt = &alts[i];
                let Some(cl) = alt.using_clause_after(k, j) else { return false };
                let Some(mapping) = Self::map_args(&self.syms, cl, &shapes) else { return false };
                let params: Vec<TypeId> = (0..shapes.len()).map(|a| cl.params[mapping.param(a)].ty).collect();
                let mark = self.snapshot();
                let subst = self.alt_subst(alt, explicit);
                let ok = params.iter().zip(&types).all(|(&declared, ty)| match ty {
                    Some(ty) => {
                        let pty = self.types.subst(declared, &subst);
                        self.is_compatible(*ty, pty)
                    }
                    None => true,
                });
                self.rollback(&mark);
                ok
            })
            .collect();
        Some(if typed.is_empty() { sized } else { typed })
    }

    fn pick(&mut self, alts: &[Alt], compatible: Vec<usize>, explicit: &[TypeId]) -> Result<usize, Failure> {
        if compatible.is_empty() {
            return Err(Failure::NoneApplicable);
        }
        let best = self.narrow_most_specific(alts, compatible, explicit, None);
        match best.as_slice() {
            [one] => Ok(*one),
            _ => Err(Failure::Ambiguous(best)),
        }
    }

    /// What dotc falls back on between alternatives of which none is most specific: those
    /// whose result takes no further arguments, then those that declare no default arguments,
    /// each taken of every alternative and resolved again among those that are applicable where
    /// some but not all of them are (dotty's `resolveOverloaded1`, `noCurried` and `noDefaults`);
    /// where neither narrows, the resolution again with the expected type's result kept (`deepPt`,
    /// Applications.scala 2852 and 2880, the first having ignored it, `IgnoredProto`): of the
    /// alternatives left those the last list's arguments still apply to with their result
    /// conforming to it, under the constraints those arguments put on the type parameters
    /// (`f[T](a: A[T]): T` takes an `AB <: A[Int]` as an `Int`), the most specific; none of them
    /// being none applicable. An earlier list constrains nothing there: dotty resolves a later list
    /// on the alternatives mapped past the earlier ones (`resolveMapped`, `skipParamClause`'s
    /// `instantiate`).
    fn break_tie(&mut self, alts: &[Alt], best: Vec<usize>, applicable: &[usize], explicit: &[TypeId], lists: &[&ListInfo], expected: Option<TypeId>) -> Result<usize, Failure> {
        let applied = lists.len();
        let k = applied - 1;
        let mut pool: Vec<usize> = (0..alts.len()).collect();
        let mut best = best;
        loop {
            let uncurried: Vec<usize> = pool.iter().copied().filter(|&i| alts[i].explicit_clauses().count() <= applied).collect();
            let no_defaults: Vec<usize> = pool.iter().copied().filter(|&i| !alts[i].has_defaults()).collect();
            let narrower = if uncurried.len() == 1 {
                uncurried
            } else if uncurried.len() > 1 && uncurried.len() < pool.len() {
                uncurried
            } else if no_defaults.len() >= 1 && no_defaults.len() < pool.len() {
                no_defaults
            } else {
                break;
            };
            pool = narrower;
            let candidates: Vec<usize> = pool.iter().copied().filter(|i| applicable.contains(i)).collect();
            if candidates.is_empty() {
                return Err(Failure::Ambiguous(best));
            }
            best = self.narrow_most_specific(alts, candidates, explicit, Some(k));
            if let [one] = best.as_slice() {
                return Ok(*one);
            }
        }
        let Some(exp) = self.concrete_expected(expected).filter(|&t| t != ANY && self.canon(t) != self.b.t_unit) else {
            return Err(Failure::Ambiguous(best));
        };
        let conforming: Vec<usize> = pool
            .iter()
            .copied()
            .filter(|i| applicable.contains(i))
            .filter(|&i| {
                let mark = self.snapshot();
                let subst = self.alt_subst(&alts[i], explicit);
                let ok = self.is_applicable_in(&alts[i], &subst, lists, k) && {
                    let value = self.value_type(&alts[i], &subst, applied, Norm::Applied);
                    self.is_compatible(value, exp)
                };
                self.rollback(&mark);
                ok
            })
            .collect();
        if conforming.is_empty() {
            return Err(Failure::NoneApplicable);
        }
        // Compared by the list being resolved, as dotty's retry resolves the problem mapped to it
        // (`resolveMapped` of each further clause).
        match self.narrow_most_specific(alts, conforming, explicit, Some(k)).as_slice() {
            [one] => Ok(*one),
            best => Err(Failure::Ambiguous(best.to_vec())),
        }
    }

    /// Several arguments for the one parameter of an alternative are passed as a tuple, when
    /// no alternative takes them as they are; of several alternatives that take one argument
    /// the most specific is chosen, as dotc resolves the overload again with the arguments
    /// tupled (`+? ("page", 1)` of http4s's `+?[K, T](param: (K, T))` beside `+?[K](name: K)`).
    fn tupled_alternative(&mut self, alts: &[Alt], cands: &[usize], list: &ArgList, explicit: &[TypeId]) -> Result<usize, Failure> {
        let positional = list.args.len() > 1
            && self.arg_shapes(list).iter().all(|a| a.name.is_none() && a.shape != Shape::Splice);
        let n = list.args.len();
        let single: Vec<usize> = cands
            .iter()
            .copied()
            .filter(|&i| {
                let Some(p) = alts[i].clause(0).filter(|cl| cl.params.len() == 1 && !cl.params[0].repeated) else {
                    return false;
                };
                let mark = self.snapshot();
                let subst = self.alt_subst(&alts[i], &[]);
                let pty = self.types.subst(p.params[0].ty, &subst);
                let holds = self.holds_tuple(pty, n);
                self.rollback(&mark);
                holds
            })
            .collect();
        if !positional || single.is_empty() {
            return Err(Failure::NoneApplicable);
        }
        match self.narrow_most_specific(alts, single, explicit, Some(0)).as_slice() {
            [one] => Ok(*one),
            best => Err(Failure::Ambiguous(best.to_vec())),
        }
    }

    /// dotty's resolution of a reference without arguments under the `SelectionProto` of the
    /// member selected on it (`resolveOverloaded`, Applications.scala 2418): `resolve_selected_in`
    /// without views, and again with them where that finds none (`resolve`'s two passes, 2474);
    /// none or several left, the alternative without parameters (`tryParameterless`, Typer.scala
    /// 4430).
    fn resolve_selected(&mut self, alts: &[Alt], cands: &[usize], explicit: &[TypeId], name: Name) -> Result<usize, Failure> {
        let choice = match self.resolve_selected_in(alts, cands, explicit, name, false, 0) {
            Err(Failure::NoneApplicable) => self.resolve_selected_in(alts, cands, explicit, name, true, 0),
            choice => choice,
        };
        // `isParameterless` looks past type parameters (`stripPoly`): `def foo[A]: Int` takes none.
        choice.or_else(|failure| {
            let parameterless: Vec<usize> = (0..alts.len()).filter(|&i| alts[i].sig.clauses.is_empty()).collect();
            let empty_parens = (0..alts.len()).find(|&i| matches!(alts[i].sig.clauses.as_slice(), [c] if !c.is_using && c.params.is_empty()));
            match (parameterless.as_slice(), empty_parens) {
                ([one], _) => Ok(*one),
                (_, Some(i)) => Ok(i),
                _ => Err(failure),
            }
        })
    }

    /// `resolveOverloaded1` of the alternatives `pool` under the selection of `name` (2676): those
    /// whose value, normalized (`ProtoTypes.normalize`, 928: a using clause gives way to its
    /// result, an explicit one becomes the function type it expands to, `value_type`), has the
    /// member (`SelectionProto.isMatchedBy`, ProtoTypes.scala 257), through a view where `views`
    /// (`viewExists`), or under the `deep` selection whose member applies to its arguments; where
    /// none does, the one alternative that is no method once normalized, which a view may still
    /// convert (2691). Of several, the most specific; where several are, those that take no
    /// further list, then those that declare no defaults, resolved again where they narrow
    /// (`noCurried`, `noDefaults`, 2748); else the selection deepened past its ignored member
    /// prototype (`deepPt`, 2764).
    fn resolve_selected_in(&mut self, alts: &[Alt], pool: &[usize], explicit: &[TypeId], name: Name, views: bool, depth: u8) -> Result<usize, Failure> {
        let top = self.selections.len() - 1;
        let mut found: Vec<usize> = Vec::new();
        for &i in pool {
            let mark = self.snapshot();
            let subst = self.alt_subst(&alts[i], explicit);
            let value = self.value_type(&alts[i], &subst, 0, Norm::Selected(name));
            let ok = match depth {
                0 => self.selection_matches(value, name, views),
                _ => self.selection_deep(value, top, depth, views),
            };
            self.rollback(&mark);
            if ok {
                found.push(i);
            }
        }
        if found.is_empty() {
            let convertible: Vec<usize> = pool.iter().copied().filter(|&i| alts[i].explicit_clauses().next().is_none()).collect();
            if let [one] = convertible.as_slice() {
                found.push(*one);
            }
        }
        if found.is_empty() {
            return Err(Failure::NoneApplicable);
        }
        let best = self.narrow_most_specific(alts, found, explicit, None);
        if let [one] = best.as_slice() {
            return Ok(*one);
        }
        let uncurried: Vec<usize> = pool.iter().copied().filter(|&i| alts[i].explicit_clauses().count() <= 1).collect();
        let no_defaults: Vec<usize> = pool.iter().copied().filter(|&i| !alts[i].has_defaults()).collect();
        for narrower in [uncurried, no_defaults] {
            match narrower.as_slice() {
                [one] => return Ok(*one),
                n if n.len() > 1 && n.len() < pool.len() => return self.resolve_selected_in(alts, &narrower, explicit, name, views, depth),
                _ => {}
            }
        }
        if depth < self.selection_levels(top) {
            return self.resolve_selected_in(alts, pool, explicit, name, views, depth + 1);
        }
        Err(Failure::Ambiguous(best))
    }

    /// A reference without arguments: the alternatives whose type as a value fits what is
    /// expected, a method counting as the function it expands to.
    fn narrow_by_expected(&mut self, alts: &[Alt], cands: &[usize], explicit: &[TypeId], expected: Option<TypeId>) -> Vec<usize> {
        let Some(expected) = expected else { return cands.to_vec() };
        cands
            .iter()
            .copied()
            .filter(|&i| {
                // An open variable stands for the function type among its bounds, if any.
                let arity = alts[i].clause(0).map_or(0, |cl| cl.params.len());
                let exp = self.function_bound(expected, arity);
                let exp = self.deref_canonical(exp);
                if matches!(self.types.get(exp), Type::Var(_)) || exp == ANY || exp == self.b.t_unit {
                    return true;
                }
                let mark = self.snapshot();
                let subst = self.alt_subst(&alts[i], explicit);
                let value = self.value_type(&alts[i], &subst, 0, Norm::Expected(exp));
                let ok = self.is_sub(value, exp);
                self.rollback(&mark);
                ok
            })
            .collect()
    }

    /// dotty's `resolveOverloaded` where a function type is expected and no alternative is
    /// compatible with it as a whole: those that apply to its parameter types, its result
    /// disregarded when it is `Unit` (`narrowByTypes`, `ProtoTypes.constrainResult`'s
    /// `disregardProto`): `foreach(queue.enqueue)` takes `enqueue(elem)`, whose `this.type` result
    /// a `Unit` function discards.
    fn narrow_by_function_params(&mut self, alts: &[Alt], cands: &[usize], explicit: &[TypeId], expected: Option<TypeId>) -> Vec<usize> {
        let Some(expected) = expected else { return Vec::new() };
        let expected = self.deref(expected);
        let Some((params, result)) = self.as_function(expected) else { return Vec::new() };
        let result = self.deref_canonical(result);
        cands
            .iter()
            .copied()
            .filter(|&i| {
                let Some(clause) = alts[i].explicit_clauses().next() else { return false };
                if clause.params.len() != params.len() || clause.params.iter().any(|p| p.repeated || p.by_name) {
                    return false;
                }
                let mark = self.snapshot();
                let subst = self.alt_subst(&alts[i], explicit);
                let formals: Vec<TypeId> = clause.params.iter().map(|p| p.ty).collect();
                let mut ok = params.iter().zip(&formals).all(|(&arg, &formal)| {
                    let formal = self.types.subst(formal, &subst);
                    self.is_sub(arg, formal)
                });
                if ok && result != self.b.t_unit && !matches!(self.types.get(result), Type::Var(_)) {
                    let value = self.value_type(&alts[i], &subst, 1, Norm::Applied);
                    ok = self.is_sub(value, result);
                }
                self.rollback(&mark);
                ok
            })
            .collect()
    }

    /// The type an alternative has as a value once `applied` of its argument lists are given:
    /// dotty's `ProtoTypes.normalize` (928) under the prototype `norm`, a using clause giving way to
    /// its result and an explicit one becoming the function type it expands to. Against an
    /// expected type or a selection, a context function result gives way to its own result
    /// (`asContextFunctionType`, 951), and a clause without parameters stays a function only
    /// where that function fits the prototype (`ft frozen_<:< pt`, 946), else its result.
    fn value_type(&mut self, alt: &Alt, subst: &Subst, applied: usize, norm: Norm) -> TypeId {
        let clauses: Vec<&ClauseSig> = alt.explicit_clauses().skip(applied).collect();
        let mut ty = self.types.subst(alt.sig.ret, subst);
        let follows = match norm {
            Norm::Applied => false,
            Norm::Selected(_) => true,
            Norm::Expected(exp) => self.as_context_function(exp).is_none(),
        };
        if follows {
            for _ in 0..8 {
                let Some((_, result)) = self.as_context_function(ty) else { break };
                ty = result;
            }
        }
        for clause in clauses.into_iter().rev() {
            let params: Vec<TypeId> = clause
                .params
                .iter()
                .map(|p| {
                    let t = self.types.subst(p.ty, subst);
                    match (p.repeated, self.seq_class()) {
                        (true, Some(seq)) => self.applied_class(seq, &[t]),
                        _ => t,
                    }
                })
                .collect();
            let function = self.fun_type(&params, ty);
            ty = match norm {
                _ if !params.is_empty() => function,
                Norm::Applied => function,
                Norm::Expected(exp) => {
                    if self.is_sub(function, exp) {
                        function
                    } else {
                        ty
                    }
                }
                Norm::Selected(name) => {
                    if self.selection_matches(function, name, false) {
                        function
                    } else {
                        ty
                    }
                }
            };
        }
        ty
    }

    fn within_bounds(&mut self, alt: &Alt, explicit: &[TypeId]) -> bool {
        let mut subst = alt.owner_subst.clone();
        subst.extend(alt.sig.tparams.iter().copied().zip(explicit.iter().copied()));
        alt.sig.tparams.iter().zip(explicit).all(|(&tp, &arg)| {
            let (upper, lower) = (self.syms.tparam(tp).upper, self.syms.tparam(tp).lower);
            let mark = self.snapshot();
            let upper = self.types.subst(upper, &subst);
            let lower = self.types.subst(lower, &subst);
            let ok = self.is_sub(arg, upper) && self.is_sub(lower, arg);
            self.rollback(&mark);
            ok
        })
    }

    /// The type parameters of an alternative as fresh variables within their bounds, or as the
    /// type arguments that were written.
    fn alt_subst(&mut self, alt: &Alt, explicit: &[TypeId]) -> Subst {
        let mut subst = alt.owner_subst.clone();
        for (i, &tp) in alt.sig.tparams.iter().enumerate() {
            let t = match explicit.get(i) {
                Some(&t) => t,
                None => self.fresh_var(),
            };
            subst.push((tp, t));
        }
        for &tp in &alt.sig.tparams {
            let (upper, lower) = (self.syms.tparam(tp).upper, self.syms.tparam(tp).lower);
            if upper == ANY && lower == NOTHING {
                continue;
            }
            let var = self.types.param(tp);
            let var = self.types.subst(var, &subst);
            if self.canon(upper) != ANY {
                let u = self.types.subst(upper, &subst);
                self.is_sub(var, u);
            }
            if self.canon(lower) != NOTHING {
                let l = self.types.subst(lower, &subst);
                self.is_sub(l, var);
            }
        }
        subst
    }

    fn arg_shapes(&self, list: &ArgList) -> Vec<ArgShape> {
        list.args.iter().map(|a| self.arg_shape(a)).collect()
    }

    fn arg_shape(&self, arg: &ArgSrc) -> ArgShape {
        let ast = self.cur_ast();
        let e = match arg {
            ArgSrc::Ast(e) | ArgSrc::Hoisted(e) => *e,
            ArgSrc::Named(name, ..) => return ArgShape { name: Some(*name), shape: Shape::Plain },
            ArgSrc::Typed(..) => return ArgShape { name: None, shape: Shape::Plain },
            ArgSrc::ForLambda(..) => return ArgShape { name: None, shape: Shape::Lambda(1, false) },
        };
        let (name, mut value) = match ast.expr(e) {
            Expr::NamedArg(n, v) => (Some(n), v),
            _ => (None, e),
        };
        loop {
            match ast.expr(value) {
                Expr::Parens(inner) => value = inner,
                Expr::Block(stmts) => match ast.stmt_list(stmts) {
                    [Stmt::Expr(inner)] => value = *inner,
                    _ => break,
                },
                _ => break,
            }
        }
        let shape = match ast.expr(value) {
            Expr::Lambda(params, _) => {
                let lps = &ast.lambda_params[params.range()];
                // `() => e` has no parameter types to tell the alternatives apart by: its shape
                // does, a trait taking it through SAM conversion included.
                if !lps.is_empty() && lps.iter().all(|p| p.contextual) && lps.iter().any(|p| p.ty.is_none()) {
                    Shape::ContextLambda(lps.len())
                } else if lps.is_empty() || lps.iter().any(|p| p.ty.is_none()) {
                    Shape::Lambda(lps.len(), lps.len() == 1 && lps[0].cases)
                } else {
                    Shape::Plain
                }
            }
            Expr::Typed(_, t) if matches!(ast.ty(t), TyExpr::Repeated(_)) => Shape::Splice,
            _ => Shape::Plain,
        };
        ArgShape { name, shape }
    }

    /// The parameter each argument of a list goes to, when the list fits the clause: by
    /// position or by name, a repeated parameter taking the rest, defaults filling what is left.
    fn map_args(syms: &Symbols, clause: &ClauseSig, args: &[ArgShape]) -> Option<Mapping> {
        let n = clause.params.len();
        let plain = args.len() == n
            && args.iter().all(|a| a.name.is_none() && a.shape != Shape::Splice)
            && !clause.params.last().map_or(false, |p| p.repeated);
        if plain {
            return Some(Mapping::InOrder);
        }
        let mut filled = vec![false; n];
        let mut spliced = vec![false; n];
        let mut out = Vec::with_capacity(args.len());
        let mut pos = 0usize;
        for a in args {
            let i = match a.name {
                Some(name) => {
                    let i = clause.params.iter().position(|p| super::apply::takes_named(syms, p, name))?;
                    if filled[i] {
                        return None;
                    }
                    pos = pos.max(i + 1);
                    i
                }
                None => {
                    let i = if pos < n {
                        pos
                    } else if n > 0 && clause.params[n - 1].repeated {
                        n - 1
                    } else {
                        return None;
                    };
                    if filled[..i].iter().any(|f| !f) {
                        return None;
                    }
                    if !clause.params[i].repeated {
                        pos += 1;
                    }
                    i
                }
            };
            // A spread is the whole of a repeated parameter's arguments, as scalac has it.
            if a.shape == Shape::Splice && (!clause.params[i].repeated || filled[i]) {
                return None;
            }
            if filled[i] && spliced[i] {
                return None;
            }
            filled[i] = true;
            spliced[i] = a.shape == Shape::Splice;
            out.push(i);
        }
        let complete = clause.params.iter().zip(&filled).all(|(p, &f)| f || p.has_default || p.repeated);
        complete.then_some(Mapping::To(out))
    }

    /// The alternatives of `cands` beside `fitting` that the shapes `args` fit once a function
    /// literal is admitted to a partial function and tupled, whichever pass took it: those dotc's
    /// first pass kept the literal from, which its `adaptByResult` still reads (Applications.scala
    /// 2448), as it reads every alternative by its result alone. `val s: String = choose(x => x + 1)`
    /// takes the partial function's alternative where the function's result is an `Int`, and
    /// `val r: Int = f((x, y) => x + y)` the partial function of a pair beside
    /// `f(g: (Int, Int) => Int): String`.
    fn kept_from_partial(&mut self, alts: &[Alt], cands: &[usize], fitting: &[usize], k: usize, args: &[ArgShape]) -> Vec<usize> {
        if !args.iter().any(|a| matches!(a.shape, Shape::Lambda(_, false))) {
            return Vec::new();
        }
        cands.iter().copied().filter(|&i| !fitting.contains(&i) && self.shape_fits(&alts[i], k, args, true, true)).collect()
    }

    /// Whether the shapes of the arguments `args` fit the clause `k` of `alt`: `partial` admits
    /// a function literal that is no `{ case ... }` to a partial function (`takes_function`).
    fn shape_fits(&mut self, alt: &Alt, k: usize, args: &[ArgShape], untupled: bool, partial: bool) -> bool {
        let Some(clause) = alt.clause(k) else {
            // `x.toString()` next to `toString(radix)`: the empty parentheses of Java.
            if k == 0 && args.is_empty() && self.takes_java_parens(alt.sym) {
                return true;
            }
            // A result that is a function takes the arguments through its `apply`, as does one
            // with an `apply` member, which the application resolves in its turn.
            return k == 0
                && match self.as_function(alt.sig.ret) {
                    Some((ps, _)) => ps.len() == args.len(),
                    None => self.find_member(alt.sig.ret, names::APPLY).is_some(),
                };
        };
        let Some(mapping) = Self::map_args(&self.syms, clause, args) else { return false };
        args.iter().enumerate().all(|(j, a)| match a.shape {
            Shape::Lambda(arity, any_arity) => self.takes_function(clause.params[mapping.param(j)].ty, arity, any_arity, untupled, partial),
            Shape::ContextLambda(arity) => self.takes_context_function(clause.params[mapping.param(j)].ty, arity),
            _ => true,
        })
    }

    /// Whether a context function literal of `arity` parameters can stand where `pty` is
    /// expected: a context function of as many parameters, or what is no class (a type
    /// parameter, an abstract type) or the top of the classes, which its shape conforms to.
    fn takes_context_function(&mut self, pty: TypeId, arity: usize) -> bool {
        let t = self.deref(pty);
        let t = if matches!(self.types.get(t), Type::Alias(..)) { self.dealias(t) } else { t };
        let Type::Class(c, args) = self.types.get(t) else { return !matches!(self.types.get(t), Type::Lit(_)) };
        if self.is_context_function_class(c) {
            return self.types.items(args).len() - 1 == arity;
        }
        c == self.b.any_ref || t == ANY
    }

    /// Whether a function literal of `arity` parameters can stand where `pty` is expected; one
    /// that is no `{ case ... }` stands for a partial function only where `partial` is set.
    fn takes_function(&mut self, pty: TypeId, arity: usize, any_arity: bool, untupled: bool, partial: bool) -> bool {
        // An alias kept by name (zio's `URIO[R, A]`) takes a literal where what it stands for does.
        let t = self.deref(pty);
        let t = if matches!(self.types.get(t), Type::Alias(..)) { self.dealias(t) } else { t };
        let Type::Class(c, args) = self.types.get(t) else { return !matches!(self.types.get(t), Type::Lit(_)) };
        if self.is_function_class(c) {
            let n = self.types.items(args).len() - 1;
            return any_arity || n == arity || (untupled && n == 1 && arity > 1);
        }
        // A lambda of one parameter, or of the elements of a tuple, is a partial function
        // defined everywhere, or where the cases of a match that is its body apply (dotc's
        // `ExpandSAMs`).
        if self.is_partial_function(c) {
            return any_arity || (partial && (arity == 1 || (untupled && arity > 1)));
        }
        // A context function takes a function literal, which is wrapped, when its result does.
        if self.is_context_function_class(c) {
            return match self.as_context_function(t) {
                Some((_, result)) => self.takes_function(result, arity, any_arity, untupled, partial),
                None => true,
            };
        }
        // A trait or an abstract class takes a function literal through SAM conversion alone,
        // so one with several abstract methods (tapir's `Mapping`) rules the alternative out,
        // as dotc's shape pass does.
        let sam = |t: &mut Self, n: usize| t.class_is_sam(c, n);
        let takes = if any_arity {
            (0..=3).any(|n| sam(self, n))
        } else {
            sam(self, arity) || (untupled && arity > 1 && sam(self, 1))
        };
        // A class the function class derives from (`AnyRef`) takes the literal as a function.
        takes || (!any_arity && c == self.b.any_ref) || (!any_arity && {
            let f = self.function_class(arity);
            self.complete_class(f);
            self.syms.class(f).base_types.iter().any(|&(b, _)| b == c)
        })
    }

    /// Whether class `c` is a SAM type of `arity` parameters, remembered per class: the shape
    /// pass asks for every function literal against a trait parameter.
    fn class_is_sam(&mut self, c: ClassId, arity: usize) -> bool {
        if let Some(&known) = self.sam_arity.get(&(c, arity as u8)) {
            return known;
        }
        let t = self.types.class(c, &[]);
        let known = self.sam_method(t, arity).is_some();
        self.sam_arity.insert((c, arity as u8), known);
        known
    }

    /// Types the arguments of a list that can be typed before an alternative is chosen, each
    /// once: against the parameter type where the candidates agree on it, on its own otherwise.
    /// A function literal is left to its shape unless the candidates agree on the types of its
    /// parameters: typed with those, its result tells the candidates apart.
    fn pretype_args(&mut self, alts: &[Alt], cands: &[usize], k: usize, list: &mut ArgList, shapes: Vec<ArgShape>, open: bool, explicit: &[TypeId]) -> ListInfo {
        let mappings: Vec<Option<Mapping>> =
            cands.iter().map(|&i| alts[i].clause(k).and_then(|cl| Self::map_args(&self.syms, cl, &shapes))).collect();
        let mut types = vec![None; shapes.len()];
        let mut literals: Vec<Option<TypeId>> = Vec::new();
        let mut lambdas = vec![None; shapes.len()];
        let mut function_names = Vec::new();
        for j in 0..shapes.len() {
            // A spread's sequence is typed on its own: the alternatives are told apart by its
            // elements, and the application types it again against the one chosen.
            if shapes[j].shape == Shape::Splice {
                if let Some(ArgSrc::Ast(e) | ArgSrc::Hoisted(e)) = list.args.get(j) {
                    if let Expr::Typed(inner, _) = self.cur_ast().expr(*e) {
                        // Typed for its type alone: what the typing wrote goes.
                        let mark = self.attempt();
                        let (_, ty) = self.type_expr(inner, None);
                        self.retract(mark);
                        types[j] = Some(ty);
                    }
                }
                continue;
            }
            let is_lambda = matches!(shapes[j].shape, Shape::Lambda(..) | Shape::ContextLambda(_));
            let is_cases = matches!(shapes[j].shape, Shape::Lambda(_, true));
            // A `{ case ... }` literal is typed as a partial function when a candidate takes one
            // (dotty's `pretypeArgs`, `Applications.scala` 2862 to 2869), and the typed literal
            // goes to whichever candidate is chosen, a partial function being a function.
            let (common, any_partial) = self.agreed_formal(alts, cands, &mappings, k, j, explicit, is_lambda);
            let e = match list.args[j] {
                ArgSrc::Ast(e) | ArgSrc::Hoisted(e) => e,
                ArgSrc::Typed(te, ty) | ArgSrc::Named(_, te, ty) => {
                    types[j] = Some(self.proxy_declared(te).unwrap_or(ty));
                    continue;
                }
                // A generator's function is a function literal dotty's `Desugar.makeFor` wrote,
                // typed ahead as a written one is (`pretypeArgs`): its result tells `map`'s
                // alternatives apart (`for (k, v) <- m yield k + v` an `Iterable` of a `Map`).
                ArgSrc::ForLambda(binder, rest) => {
                    if let Some((_, params)) = common {
                        let (result, v) = self.fresh_var_id();
                        let expected = self.fun_type(&params, result);
                        self.wildcard_results.push(v);
                        let (te, ty) = self.type_for_lambda(binder, rest, expected, list.span);
                        self.wildcard_results.pop();
                        if let Some((_, r)) = self.as_function(ty) {
                            lambdas[j] = Some((te, ty, r));
                        }
                    }
                    continue;
                }
            };
            let value = match self.cur_ast().expr(e) {
                Expr::NamedArg(_, v) => v,
                _ => e,
            };
            // The names the argument's value comes out of and the candidates that take a function
            // of it, which a name alone gives them (`ListInfo::function_names`).
            let mut names = Vec::new();
            let mut takers = Vec::new();
            if self.index.is_some() {
                super::index::result_names(self.cur_ast(), value, &mut names);
                if !names.is_empty() {
                    for (ci, &i) in cands.iter().enumerate() {
                        let Some(p) = mappings[ci].as_ref().and_then(|m| Some(&alts[i].clause(k)?.params[m.param(j)])) else { continue };
                        let pty = self.types.subst(p.ty, &alts[i].owner_subst);
                        if self.expects_function(pty, 4) {
                            takers.push(i);
                        }
                    }
                }
            }
            if is_lambda {
                let Some((_, params)) = common else { continue };
                let (result, v) = self.fresh_var_id();
                let partial = is_cases && any_partial;
                let partial_function = if partial { self.partial_function_class() } else { None };
                let expected = match (partial, partial_function, params.as_slice()) {
                    (true, Some(pf), [a]) => self.applied_class(pf, &[*a, result]),
                    _ => self.fun_type(&params, result),
                };
                let prof = self.prof(Kind::Retry, self.cur_ast().expr_span(value), About::None);
                self.wildcard_results.push(v);
                let (te, ty) = self.type_expr(value, Some(expected));
                self.wildcard_results.pop();
                if let Some(p) = prof {
                    self.profile.typed_ahead(p, te);
                }
                let result = match self.as_partial_function(ty) {
                    Some((_, r)) => Some(r),
                    None => self.as_function(ty).map(|(_, r)| r),
                };
                if let Some(r) = result {
                    lambdas[j] = Some((te, ty, r));
                }
                continue;
            }
            // Against an open variable an argument keeps the type arguments open that nothing
            // in it settles, for the parameter of the chosen alternative to settle; that takes an
            // application which solves them afterwards.
            // A name of an overloaded method whose alternatives all take parameters is left for
            // the alternative chosen to type against its parameter, which picks among them: typed
            // ahead (`FunProto.typedArgs`), such a name stays overloaded. One with a parameterless
            // alternative is typed ahead as that alternative, which `isAsSpecific` prefers to
            // every method.
            // Where the candidates agree on no type for it, an argument that is no function literal is
            // typed as one is: against the function of the parameter types they agree on and a
            // wildcard's result (dotty's `pretypeArgs` takes every argument, `Applications.scala` 2841
            // to 2876), so that a method named there is expanded with those types. No by-name or
            // repeated parameter's formal is a function type there (2846 to 2848), and a function of
            // no parameters gives none to agree on (2852).
            let plain = cands.iter().enumerate().all(|(ci, &i)| {
                let p = mappings[ci].as_ref().and_then(|m| Some(&alts[i].clause(k)?.params[m.param(j)]));
                p.is_some_and(|p| !p.by_name && !p.repeated)
            });
            let function = match common {
                None if plain => self.agreed_formal(alts, cands, &mappings, k, j, explicit, true).0.filter(|(_, params)| !params.is_empty()),
                _ => None,
            };
            let pretyped = match function {
                Some((_, params)) => {
                    let (result, v) = self.fresh_var_id();
                    let expected = self.fun_type(&params, result);
                    self.wildcard_results.push(v);
                    let pretyped = self.pretype_value(value, Some(expected), open);
                    self.wildcard_results.pop();
                    pretyped
                }
                None => self.pretype_value(value, common.map(|(t, _)| t), open),
            };
            let Some((te, ty, literal)) = pretyped else { continue };
            if let Some(lit) = literal {
                literals.resize(shapes.len(), None);
                literals[j] = Some(lit);
            }
            if !takers.is_empty() {
                function_names.extend(names.iter().map(|&n| (n, te, takers.clone())));
            }
            let ty = match self.enum_case_new {
                Some((new, precise)) if new == te => precise,
                _ => ty,
            };
            let te = match list.args[j] {
                ArgSrc::Hoisted(_) => {
                    let span = self.cur_ast().expr_span(value);
                    self.hoist(te, ty, span)
                }
                _ => te,
            };
            let at = self.cur_ast().expr_span(value);
            self.overload_arg_spans.push((te, at));
            list.args[j] = match shapes[j].name {
                Some(name) => ArgSrc::Named(name, te, ty),
                None => ArgSrc::Typed(te, ty),
            };
            // The alternatives are ranked by a parameter of the body under expansion at its
            // declared type, as scalac chose among them at the definition.
            types[j] = Some(self.proxy_declared(te).unwrap_or(ty));
        }
        ListInfo { shapes, types, literals, lambdas, function_names }
    }

    /// What the candidates agree on for argument `j` of list `k`: its parameter's type, or with
    /// `function` the parameter types of the function or partial function each takes for it
    /// (dotty's `pretypeArgs`, `Applications.scala` 2844 to 2860), as one type to compare by and as
    /// the list; and whether a candidate takes a partial function. None where the type names a type
    /// parameter of its candidate or two candidates differ, in the number of parameters too (2853).
    #[allow(clippy::too_many_arguments)]
    fn agreed_formal(&mut self, alts: &[Alt], cands: &[usize], mappings: &[Option<Mapping>], k: usize, j: usize, explicit: &[TypeId], function: bool) -> (Option<(TypeId, Vec<TypeId>)>, bool) {
        let mut common: Option<(TypeId, Vec<TypeId>)> = None;
        let mut any_partial = false;
        for (ci, &i) in cands.iter().enumerate() {
            let alt = &alts[i];
            let agreed = (|| {
                let mapping = mappings[ci].as_ref()?;
                let p = &alt.clause(k)?.params[mapping.param(j)];
                let mut pty = self.types.subst(p.ty, &alt.owner_subst);
                // Explicit type arguments are every alternative's (dotty's `PolyProto` case,
                // `resolveMapped` over `alt.widen.appliedTo(targs)`), and its formals are
                // compared with them applied.
                if !explicit.is_empty() && explicit.len() == alt.sig.tparams.len() {
                    let targs: Subst = alt.sig.tparams.iter().copied().zip(explicit.iter().copied()).collect();
                    pty = self.types.subst(pty, &targs);
                }
                let (key, params) = if function {
                    let params = match self.as_partial_function(pty) {
                        Some((a, _)) => {
                            any_partial = true;
                            vec![a]
                        }
                        None => self.as_function(pty)?.0,
                    };
                    (self.tuple_or_unit(&params), params)
                } else {
                    (pty, Vec::new())
                };
                if self.mentions_type_params(key, &alt.sig.tparams) {
                    return None;
                }
                match &common {
                    Some((t, ps)) if ps.len() != params.len() || !self.same_type(*t, key) => None,
                    _ => Some((key, params)),
                }
            })();
            common = agreed;
            if common.is_none() {
                break;
            }
        }
        (common, any_partial)
    }

    /// An argument's value typed before an alternative is chosen, once (dotty's
    /// `FunProto.typedArgs`, ProtoTypes.scala 508: `typer.typed`, a transparent call expanded as
    /// it types one): against `common` where the candidates agree on its parameter's type, against
    /// an open variable where `open`, alone otherwise; with its literal type where it is a literal
    /// written as the argument and nothing was agreed (dotty's `ConstantType`, which teq's typing
    /// without an expected type widens), what the applicability test takes where a parameter takes
    /// the literal and not its class (`f("k")` beside `f(k: "k")` and `f(k: "v")`,
    /// `pass_typed_literals`; a constant an expansion folded is no literal: `(1: Any)` of a
    /// transparent method stays `Any`). `None` for a name of an overloaded method whose
    /// alternatives all take parameters, left for the alternative chosen to type against its
    /// parameter, which picks among them: typed ahead, such a name stays overloaded; one with a
    /// parameterless alternative is typed ahead as that alternative, which `isAsSpecific` prefers
    /// to every method. The overloaded application's arguments (`pretype_args`) and a deeper
    /// selection's (`selection_arg_type`) are typed by it.
    pub(super) fn pretype_value(&mut self, value: crate::ast::ExprId, common: Option<TypeId>, open: bool) -> Option<(TExprId, TypeId, Option<TypeId>)> {
        if common.is_none() && self.names_overloaded_method(value) {
            return None;
        }
        let agreed = common.is_some();
        let expected = match common {
            Some(t) => Some(t),
            None if open => Some(self.fresh_var()),
            None => None,
        };
        let vars_before = self.tvars.len();
        let (te, ty) = self.type_expr(value, expected);
        // The argument typed alone is interpolated as dotty adapts it (`FunProto.typedArg`,
        // `interpolateTypeVars`): a variable its typing made that its type holds in one
        // direction is instantiated by that direction, before the alternatives are compared
        // and the chosen one bounds it the other way (tyrian's `div(div(br))`, whose `br`'s
        // `Html[?M]` is `Html[Nothing]`).
        if self.tvars.len() > vars_before {
            let made: Vec<TVarId> = (vars_before..self.tvars.len()).map(|i| self.tvars.id(i)).collect();
            let typed = self.zonk(ty);
            for (v, sign) in self.var_variances(typed) {
                if sign != 0 && made.contains(&v) {
                    self.solve_var_directed(v, Some(typed));
                }
            }
        }
        let written = matches!(self.cur_ast().expr(value), Expr::IntLit(_) | Expr::Number(_) | Expr::LongLit(_) | Expr::DoubleLit(_) | Expr::BoolLit(_) | Expr::CharLit(_) | Expr::StringLit(_));
        let literal = match (agreed, written) {
            (false, true) => self.fold_constant(te).map(|v| self.types.lit(v)).filter(|&lit| lit != ty),
            _ => None,
        };
        Some((te, ty, literal))
    }

    /// Whether an argument is a bare name of an overloaded method none of whose alternatives
    /// is parameterless.
    fn names_overloaded_method(&mut self, value: crate::ast::ExprId) -> bool {
        let Expr::Ident(n) = self.cur_ast().expr(value) else { return false };
        let Some(alts) = self.lookup_term(n).and_then(|r| r.sym()).and_then(|s| self.syms.alternatives(s)) else { return false };
        let alts: Vec<SymId> = alts.to_vec();
        alts.into_iter().all(|a| self.syms.sym(a).kind == SymKind::Def && !self.sig_of(a).clauses.is_empty())
    }

    /// A function literal that was typed ahead goes to the chosen alternative as it is, as
    /// dotty's cache passes it (`ProtoTypes` 556 to 572): a typed partial function to a partial
    /// function or a function, a typed function to a function. Only a function literal that is no
    /// `{ case ... }` and meets a partial function is typed again, what its first typing reported
    /// not reported twice and its matches checked as the second typing has them
    /// (`quiet_repeated_matches`; a trait taking it is never typed ahead, `as_function`).
    /// A literal argument typed ahead (`ListInfo::literals`) goes to the chosen alternative at its
    /// literal type where the parameter takes that and not the literal's class, as dotty's cached
    /// argument is of its `ConstantType` (`f[T <: Singleton](x: T)` beside `f[T](x: T)` takes
    /// `1` as `1`); elsewhere at the widened type it was typed at.
    fn pass_typed_literals(&mut self, alt: &Alt, targs: Option<ListRef>, lists: &mut [ArgList], infos: &[Option<ListInfo>]) {
        if infos.iter().flatten().all(|i| i.literals.is_empty()) {
            return;
        }
        // The type arguments written, resolved again apart from the typing that reports them.
        let explicit: Vec<TypeId> = match targs {
            Some(l) => {
                let mark = self.attempt();
                let ids = self.cur_ast().ty_list(l).to_vec();
                let explicit = ids.iter().map(|&t| self.resolve_type_ctor(t)).collect();
                self.retract(mark);
                explicit
            }
            None => Vec::new(),
        };
        let explicit_lists: Vec<usize> = (0..lists.len()).filter(|&i| !lists[i].using).collect();
        for (k, &li) in explicit_lists.iter().enumerate() {
            let Some(info) = infos.get(li).and_then(|i| i.as_ref()) else { continue };
            if info.literals.is_empty() {
                continue;
            }
            let Some(clause) = alt.clause(k) else { continue };
            let Some(mapping) = Self::map_args(&self.syms, clause, &info.shapes) else { continue };
            for (j, lit) in info.literals.iter().enumerate() {
                let Some(lit) = *lit else { continue };
                let (te, ty) = match lists[li].args[j] {
                    ArgSrc::Typed(te, ty) | ArgSrc::Named(_, te, ty) => (te, ty),
                    _ => continue,
                };
                let declared = clause.params[mapping.param(j)].ty;
                let mark = self.snapshot();
                let subst = self.alt_subst(alt, &explicit);
                let pty = self.types.subst(declared, &subst);
                let takes_literal = !self.is_compatible(ty, pty) && self.is_compatible(lit, pty);
                self.rollback(&mark);
                if takes_literal {
                    lists[li].args[j] = match info.shapes[j].name {
                        Some(name) => ArgSrc::Named(name, te, lit),
                        None => ArgSrc::Typed(te, lit),
                    };
                }
            }
        }
    }

    fn pass_typed_lambdas(&mut self, alt: &Alt, lists: &mut [ArgList], infos: &[Option<ListInfo>]) -> bool {
        let mut retyped = false;
        let explicit_lists: Vec<usize> = (0..lists.len()).filter(|&i| !lists[i].using).collect();
        for (k, &li) in explicit_lists.iter().enumerate() {
            let Some(info) = infos.get(li).and_then(|i| i.as_ref()) else { continue };
            let Some(clause) = alt.clause(k) else { continue };
            let Some(mapping) = Self::map_args(&self.syms, clause, &info.shapes) else { continue };
            for (j, lambda) in info.lambdas.iter().enumerate() {
                let Some((te, ty, _)) = *lambda else { continue };
                let pty = clause.params[mapping.param(j)].ty;
                let takes_partial = self.as_partial_function(pty).is_some();
                let typed_partial = self.as_partial_function(ty).is_some();
                // A named one that is no partial function does not meet one: dotty's cache holds
                // the `NamedArg` around the closure, which `Typer.adaptToSubType` does not convert,
                // a bare closure alone (`blockEndingInClosure`), so the argument is a mismatch,
                // reported where the named argument is written.
                if let (true, false, Some(name), ArgSrc::Ast(e) | ArgSrc::Hoisted(e)) = (takes_partial, typed_partial, info.shapes[j].name, lists[li].args[j]) {
                    let span = self.cur_ast().expr_span(e);
                    let formal = self.types.subst(pty, &alt.owner_subst);
                    self.adapt(te, ty, formal, span);
                    lists[li].args[j] = ArgSrc::Named(name, te, ERROR);
                    continue;
                }
                if (takes_partial && typed_partial) || (!takes_partial && self.as_function(pty).is_some()) {
                    lists[li].args[j] = match info.shapes[j].name {
                        Some(name) => ArgSrc::Named(name, te, ty),
                        None => ArgSrc::Typed(te, ty),
                    };
                } else {
                    retyped = true;
                    if self.profile.on {
                        self.profile.retried(te);
                    }
                }
            }
        }
        retyped
    }

    fn mentions_type_params(&mut self, t: TypeId, tparams: &[TParamId]) -> bool {
        if tparams.is_empty() {
            return false;
        }
        let blank: Subst = tparams.iter().map(|&p| (p, ERROR)).collect();
        self.types.subst(t, &blank) != t
    }

    /// One type that stands for a parameter list, to compare lists by.
    fn tuple_or_unit(&mut self, ps: &[TypeId]) -> TypeId {
        match ps {
            [] => self.b.t_unit,
            [one] => *one,
            _ => self.tuple_type(ps),
        }
    }

    /// Whether the typed arguments of the lists given so far are compatible with the
    /// parameters of `alt`. Leaves its constraints for the caller to roll back.
    fn is_applicable(&mut self, alt: &Alt, explicit: &[TypeId], lists: &[&ListInfo]) -> bool {
        let subst = self.alt_subst(alt, explicit);
        self.is_applicable_in(alt, &subst, lists, 0)
    }

    /// `is_applicable` under the substitution `subst` of `alt`'s type parameters, whose variables
    /// the arguments constrain for the caller to read on, from the list `from` on.
    fn is_applicable_in(&mut self, alt: &Alt, subst: &Subst, lists: &[&ListInfo], from: usize) -> bool {
        for (k, info) in lists.iter().enumerate().skip(from) {
            let Some(clause) = alt.clause(k) else {
                // `x.toString()` next to `toString(radix)`: the empty parentheses of Java.
                if k == 0 && info.shapes.is_empty() && self.takes_java_parens(alt.sym) {
                    return true;
                }
                return k == 0 && self.function_result_takes(alt, subst, info);
            };
            let Some(mapping) = Self::map_args(&self.syms, clause, &info.shapes) else { return false };
            for j in 0..info.shapes.len() {
                let declared = clause.params[mapping.param(j)].ty;
                // A spread's sequence has to be one of the repeated parameter's elements, which
                // are not widened one by one.
                if info.shapes[j].shape == Shape::Splice {
                    let Some(ty) = info.types[j] else { continue };
                    let elem = self.types.subst(declared, subst);
                    let Some(seq) = self.seq_class() else { continue };
                    let wanted = self.applied_class(seq, &[elem]);
                    let mark = self.snapshot();
                    let fits = self.is_sub(ty, wanted);
                    if !fits {
                        self.rollback(&mark);
                        return false;
                    }
                    continue;
                }
                if !self.view_compat && info.types[j].map_or(false, |ty| self.class_rules_out(ty, declared)) {
                    return false;
                }
                let pty = self.types.subst(declared, subst);
                if let Some((_, _, result)) = info.lambdas[j] {
                    let wanted = match self.as_partial_function(pty) {
                        Some((_, r)) => Some(r),
                        None => self.as_function(pty).map(|(_, r)| r),
                    };
                    if wanted.map_or(false, |r| !self.is_compatible(result, r)) {
                        return false;
                    }
                }
                let Some(ty) = info.types[j] else { continue };
                if !self.is_compatible(ty, pty) && !info.literals.get(j).copied().flatten().map_or(false, |lit| self.is_compatible(lit, pty)) {
                    return false;
                }
            }
            // The clause's arguments matched: a parameter left to its default has its getter read
            // (`tryDefault`'s `defaultArg.tpe.widen`, in a test application too), which completes
            // it; an alternative an argument rejected never reaches it (`tryDefault`'s `!success`).
            if !self.getters.of.is_empty() {
                let of = alt.ctor.map_or(crate::tir::DefaultOf::Method(alt.sym), crate::tir::DefaultOf::Ctor);
                let start: usize = alt.sig.clauses.iter().take(k).map(|c| c.params.len()).sum();
                let filled: Vec<usize> = (0..info.shapes.len()).map(|j| mapping.param(j)).collect();
                for (i, p) in clause.params.iter().enumerate() {
                    if p.has_default && !filled.contains(&i) {
                        if let Some(g) = self.getter_of(of, start + i) {
                            self.sig_of(g);
                        }
                    }
                }
            }
        }
        true
    }

    fn function_result_takes(&mut self, alt: &Alt, subst: &Subst, info: &ListInfo) -> bool {
        let ret = self.types.subst(alt.sig.ret, subst);
        let Some((ps, _)) = self.as_function(ret) else { return self.find_member(ret, names::APPLY).is_some() };
        ps.len() == info.types.len()
            && ps.iter().zip(&info.types).all(|(&p, t)| t.map_or(true, |t| self.is_compatible(t, p)))
    }

    /// An argument whose type is a class cannot go to a parameter whose type is a class it
    /// does not derive from, numbers aside, which widen. This settles most alternatives
    /// without a subtype test.
    fn class_rules_out(&mut self, ty: TypeId, declared: TypeId) -> bool {
        let Type::Class(wanted, _) = self.types.get(declared) else { return false };
        let ty = self.deref(ty);
        let Type::Class(actual, _) = self.types.get(ty) else { return false };
        if actual == wanted {
            return false;
        }
        let Some(info) = self.syms.class_done(actual) else { return false };
        let settled = |k: ClassKind| !matches!(k, ClassKind::Opaque | ClassKind::Builtin);
        settled(info.kind)
            && settled(self.syms.class(wanted).kind)
            && !info.base_types.iter().any(|&(b, _)| b == wanted)
    }

    /// An argument of type `ty` can be passed for a parameter of type `pty`: it conforms, or
    /// it is a number that widens to it.
    pub(super) fn is_compatible(&mut self, ty: TypeId, pty: TypeId) -> bool {
        let ty = self.capture_wildcards(ty);
        let mark = self.snapshot();
        if self.is_sub(ty, pty) {
            return true;
        }
        self.rollback(&mark);
        // An argument where a context function is expected is wrapped in one: it fits when it
        // fits the result (`(s: S) => s.x` for a `Ctx ?=> S => A`).
        if let Some((_, result)) = self.as_context_function(pty) {
            if self.as_context_function(ty).is_none() && self.is_compatible(ty, result) {
                return true;
            }
        }
        // dotc's `SAMArgOK`: a function type fits a trait with a single abstract method whose
        // function type it conforms to, so that an alternative taking `String => String` is
        // as specific as one taking `java.util.function.Function[String, String]`.
        if let Some((params, _ret)) = self.as_function(ty) {
            if let Some((_, _, sig, subst)) = self.sam_method(pty, params.len()) {
                let sam_params: Vec<TypeId> = sig.clauses[0].params.iter().map(|p| self.types.subst(p.ty, &subst)).collect();
                let sam_ret = self.types.subst(sig.ret, &subst);
                let sam_fn = self.fun_type(&sam_params, sam_ret);
                let mark = self.snapshot();
                if self.is_sub(ty, sam_fn) {
                    return true;
                }
                self.rollback(&mark);
            }
        }
        let from = self.deref(ty);
        let from = self.widen_lit(from);
        let to = self.deref(pty);
        let to = match self.types.get(to) {
            Type::Union(..) => self.numeric_member(to).unwrap_or(to),
            _ => to,
        };
        if self.numeric_widening(from, to) {
            return true;
        }
        self.view_compat && self.view_exists(ty, pty, Span::default())
    }

    // ---- specificity ----

    /// dotc's `narrowMostSpecific`: the alternatives that no other one beats.
    fn narrow_most_specific(&mut self, alts: &[Alt], cands: Vec<usize>, explicit: &[TypeId], k: Option<usize>) -> Vec<usize> {
        if cands.len() <= 1 {
            return cands;
        }
        let mut survivors: Vec<usize> = vec![cands[0]];
        for &alt in &cands[1..] {
            match self.compare_alts(alts, survivors[0], alt, explicit, k) {
                1 => {}
                -1 => {
                    let mut kept = vec![alt];
                    for &s in &survivors {
                        if self.compare_alts(alts, s, alt, explicit, k) != -1 {
                            kept.push(s);
                        }
                    }
                    survivors = kept;
                }
                _ => survivors.push(alt),
            }
        }
        let best = survivors[0];
        let mut out = vec![best];
        for &s in &survivors[1..] {
            if self.compare_alts(alts, s, best, explicit, k) >= 0 {
                out.push(s);
            }
        }
        out
    }

    /// 1 when `a` is preferred over `b`, -1 for the reverse, 0 for a draw: one point for being
    /// defined in a class that derives from the other's, one for being as specific.
    fn compare_alts(&mut self, alts: &[Alt], a: usize, b: usize, explicit: &[TypeId], k: Option<usize>) -> i32 {
        let (x, y) = (&alts[a], &alts[b]);
        let owner_score = match (self.syms.sym(x.sym).owner, self.syms.sym(y.sym).owner) {
            (Owner::Class(cx), Owner::Class(cy)) if cx != cy => {
                let derives = |t: &Self, sub: ClassId, sup: ClassId| t.syms.class(sub).base_types.iter().any(|&(c, _)| c == sup);
                if derives(self, cx, cy) {
                    1
                } else if derives(self, cy, cx) {
                    -1
                } else {
                    0
                }
            }
            _ => 0,
        };
        let wins_x = self.is_as_specific(x, y, explicit, k);
        let wins_y = self.is_as_specific(y, x, explicit, k);
        let by_type = match owner_score {
            1 if wins_x || !wins_y => 1,
            -1 if wins_y || !wins_x => -1,
            0 if wins_x != wins_y => {
                if wins_x {
                    1
                } else {
                    -1
                }
            }
            _ => 0,
        };
        if by_type != 0 {
            return by_type;
        }
        // An alternative that starts with a using clause loses to one that does not.
        let leading_using = |alt: &Alt| alt.sig.clauses.first().map_or(false, |c| c.is_using);
        match (leading_using(x), leading_using(y)) {
            (false, true) => 1,
            (true, false) => -1,
            _ => 0,
        }
    }

    /// Which of two members overloading resolution prefers by their signatures alone (SLS 6.26.3's
    /// specificity, each against the other's parameter types): `Some(true)` for `a`, `Some(false)` for
    /// `b`, `None` where neither is (export forwarders' clashes, `avoid_forwarder_clashes`).
    pub(super) fn preferred_forwarder(&mut self, a: SymId, b: SymId) -> Option<bool> {
        let alt = |t: &mut Self, s: SymId| Alt { sym: s, sig: t.sig_arc(s), owner_subst: Vec::new(), ctor: None, info: None, denoted: None, refined: None };
        let (x, y) = (alt(self, a), alt(self, b));
        let mark = self.snapshot();
        let ab = self.is_as_specific(&x, &y, &[], None);
        self.rollback(&mark);
        let ba = self.is_as_specific(&y, &x, &[], None);
        self.rollback(&mark);
        match (ab, ba) {
            (true, false) => Some(true),
            (false, true) => Some(false),
            _ => None,
        }
    }

    /// SLS 6.26.3: a method is as specific as another alternative if that one is applicable to
    /// arguments of the method's parameter types, a vararg method only against another one; a
    /// member that takes no arguments is as specific as any method.
    fn is_as_specific(&mut self, a: &Alt, b: &Alt, explicit: &[TypeId], applied: Option<usize>) -> bool {
        let k = applied.unwrap_or(0);
        let own_subst = self.explicit_subst(a, explicit);
        let Some(clause) = a.clause(k) else {
            // Where arguments are applied, a method that takes them itself comes before a
            // member whose result would take them through its `apply`.
            if b.clause(k).is_some() {
                return applied.is_none();
            }
            let mark = self.snapshot();
            let subst = self.alt_subst(b, explicit);
            let (ra, rb) = (self.types.subst(a.sig.ret, &own_subst), self.types.subst(b.sig.ret, &subst));
            let ok = self.is_compatible(ra, rb);
            self.rollback(&mark);
            return ok;
        };
        if clause.params.is_empty() && (b.is_method() || !b.sig.tparams.is_empty()) {
            return true;
        }
        let vararg = clause.params.last().map_or(false, |p| p.repeated);
        let Some(other) = b.clause(k) else { return applied.is_some() };
        if vararg && !other.params.last().map_or(false, |p| p.repeated) {
            return false;
        }
        let shapes = vec![ArgShape { name: None, shape: Shape::Plain }; clause.params.len()];
        let Some(mapping) = Self::map_args(&self.syms, other, &shapes) else { return false };
        let mark = self.snapshot();
        let subst = self.alt_subst(b, explicit);
        let ok = clause.params.iter().enumerate().all(|(j, p)| {
            let ty = self.types.subst(p.ty, &own_subst);
            let pty = self.types.subst(other.params[mapping.param(j)].ty, &subst);
            self.is_compatible(ty, pty)
        });
        self.rollback(&mark);
        ok
    }

    /// The parameter types of the alternative under comparison: its owner's arguments and,
    /// with explicit type arguments, those for its own type parameters; without them a type
    /// parameter stays abstract, as SLS 6.26.3 reads a polymorphic method.
    fn explicit_subst(&self, alt: &Alt, explicit: &[TypeId]) -> Subst {
        if explicit.is_empty() || explicit.len() != alt.sig.tparams.len() {
            return alt.owner_subst.clone();
        }
        let mut subst = alt.owner_subst.clone();
        subst.extend(alt.sig.tparams.iter().copied().zip(explicit.iter().copied()));
        subst
    }

    /// dotc's `adaptByResult`: when the result of the chosen alternative does not fit the
    /// expected type and that of another applicable one does, that one is meant.
    fn adapt_by_result(&mut self, alts: &[Alt], chosen: usize, applicable: &[usize], explicit: &[TypeId], applied: usize, expected: Option<TypeId>) -> usize {
        if applicable.len() < 2 {
            return chosen;
        }
        let Some(exp) = self.concrete_expected(expected).filter(|&t| t != ANY && self.canon(t) != self.b.t_unit) else {
            return chosen;
        };
        let conforms = |t: &mut Self, i: usize| {
            let mark = t.snapshot();
            let subst = t.alt_subst(&alts[i], explicit);
            let value = t.value_type(&alts[i], &subst, applied, Norm::Applied);
            let ok = t.is_compatible(value, exp);
            t.rollback(&mark);
            ok
        };
        if conforms(self, chosen) {
            return chosen;
        }
        let others: Vec<usize> = applicable.iter().copied().filter(|&i| i != chosen && conforms(self, i)).collect();
        match self.narrow_most_specific(alts, others, explicit, Some(0)).as_slice() {
            [one] => *one,
            _ => chosen,
        }
    }

    // ---- messages ----

    /// The checks of the matches a function literal's first typing left, where it was typed
    /// again (`pass_typed_lambdas`), report nothing: the later check of the same match is the
    /// literal's as passed, as dotc checks the cases of the tree it keeps (a plain literal typed
    /// ahead as a function and passed to a partial function is one there, `ExpandSAMs`). They
    /// are quietened in place, as the journals of the open attempts count them by position.
    fn quiet_repeated_matches(&mut self, mark: usize) {
        let matches = &mut self.deferred_matches;
        for i in mark..matches.len() {
            let (file, span) = (matches[i].file, matches[i].span);
            if matches[i + 1..].iter().any(|m| m.file == file && m.span == span) {
                matches[i].quiet = true;
            }
        }
    }

    fn drop_repeated_diagnostics(&mut self, mark: usize) {
        let items = &mut self.diags.items;
        let mut i = mark;
        while i < items.len() {
            let repeated = items[mark..i].iter().any(|d| d.file == items[i].file && d.span == items[i].span && d.msg == items[i].msg);
            if repeated {
                items.remove(i);
            } else {
                i += 1;
            }
        }
    }

    /// The types the arguments `written` got in a call no alternative took, which signature
    /// help filters the alternatives by while the call is being written.
    #[cold]
    #[inline(never)]
    fn index_failed_args(&mut self, written: &[Vec<ArgSrc>], lists: &[ArgList]) {
        for (w, l) in written.iter().zip(lists) {
            for (a, typed) in w.iter().zip(&l.args) {
                let (Some(mut e), ArgSrc::Typed(te, ty) | ArgSrc::Named(_, te, ty)) = (a.ast(), *typed) else { continue };
                if let Expr::NamedArg(_, v) = self.cur_ast().expr(e) {
                    e = v;
                }
                let span = self.cur_ast().expr_span(e);
                self.index_value(span, te, ty);
            }
        }
    }

    /// Types the arguments of the first list that are still untyped and no function literals,
    /// for the message to name their types.
    fn type_plain_args(&mut self, lists: &mut [ArgList]) {
        let Some(list) = lists.iter_mut().find(|l| !l.using) else { return };
        for j in 0..list.args.len() {
            let shape = self.arg_shape(&list.args[j]);
            let ArgSrc::Ast(e) = list.args[j] else { continue };
            if shape.shape != Shape::Plain {
                continue;
            }
            let value = match self.cur_ast().expr(e) {
                Expr::NamedArg(_, v) => v,
                _ => e,
            };
            let (te, ty) = self.type_expr(value, None);
            list.args[j] = match shape.name {
                Some(name) => ArgSrc::Named(name, te, ty),
                None => ArgSrc::Typed(te, ty),
            };
        }
    }

    /// The failure of an overloaded member none of whose methods takes the type arguments `targs`: scalac's
    /// E134 naming them, with the arguments' types.
    #[cold]
    #[inline(never)]
    fn type_arguments_unmatched(&mut self, set: SymId, alts: &[Alt], targs: ListRef, mut lists: Vec<ArgList>, dependent: bool) -> Unresolved {
        let written = self.cur_ast().ty_list(targs).to_vec();
        let explicit: Vec<TypeId> = written.into_iter().map(|t| self.resolve_type_ctor(t)).collect();
        self.type_plain_args(&mut lists);
        let msg = self.overload_failure(set, alts, &Failure::NoneApplicable, &lists, &[], None, None, &explicit);
        Unresolved { msg, lists, none_applicable: true, dependent }
    }

    /// The failure of a using application of an overloaded member none of whose methods is contextual: a
    /// method of an empty clause misses its arguments (dotty's `tryParameterless`, then `missingArgs`), and
    /// otherwise none of them matches the arguments (E134), reported as they stand.
    #[cold]
    #[inline(never)]
    fn using_unmatched(&mut self, set: SymId, alts: &[Alt], mut lists: Vec<ArgList>, dependent: bool) -> Unresolved {
        let msg = match alts.iter().find(|a| a.sig.clauses.first().is_some_and(|c| c.params.is_empty())) {
            Some(a) => format!("Missing arguments for {}", self.method_description_of(a.sym)),
            None => {
                let mut shown = lists.clone();
                for l in &mut shown {
                    l.using = false;
                }
                self.type_plain_args(&mut shown);
                let msg = self.overload_failure(set, alts, &Failure::NoneApplicable, &shown, &[], None, None, &[]);
                lists = shown;
                msg
            }
        };
        Unresolved { msg, lists, none_applicable: false, dependent }
    }

    /// scalac's E134 and E051.
    fn overload_failure(
        &mut self,
        set: SymId,
        alts: &[Alt],
        failure: &Failure,
        lists: &[ArgList],
        infos: &[Option<ListInfo>],
        expected: Option<TypeId>,
        selection: Option<Name>,
        explicit: &[TypeId],
    ) -> String {
        let listed: Vec<usize> = match failure {
            Failure::NoneApplicable => (0..alts.len()).collect(),
            Failure::Ambiguous(among) => among.clone(),
        };
        let mut out = match failure {
            Failure::NoneApplicable => "None of the overloaded alternatives of ".to_string(),
            Failure::Ambiguous(_) => "Ambiguous overload. The overloaded alternatives of ".to_string(),
        };
        // The class's own declarations, latest first, then what it inherits, as dotty's member
        // lookup lists them; the class's is the first alternative's owner.
        let first = alts.first().map_or(set, |a| a.sym);
        let own = self.syms.sym(first).owner;
        let mut sorted = listed.clone();
        // An intersection's alternatives in the order its meet made them.
        if sorted.iter().all(|&i| alts[i].denoted.is_some()) {
            sorted.sort_by_key(|&i| alts[i].denoted);
        } else {
            sorted.sort_by_key(|&i| {
                let s = self.syms.sym(alts[i].sym);
                std::cmp::Reverse((alts[i].ctor.is_none(), s.owner == own, s.span.start))
            });
        }
        // A refinement's alternative has no symbol to describe: dotty describes its information.
        let shown = |a: &Alt| a.refined.clone().unwrap_or_else(|| a.sig.clone());
        match sorted.first().map(|&i| &alts[i]).filter(|a| a.refined.is_some()) {
            Some(a) => {
                let sig = shown(a);
                out.push_str(&format!("method {}", self.sig_text(&sig)));
            }
            None => out.push_str(&self.method_description_of(first)),
        }
        out.push_str(" with types");
        let refinements = sorted.iter().any(|&i| alts[i].refined.is_some());
        for i in sorted {
            out.push_str("\n ");
            let sig = shown(&alts[i]);
            out.push_str(&self.sig_text(&sig));
        }
        out.push('\n');
        out.push_str(match failure {
            Failure::NoneApplicable => "match ",
            Failure::Ambiguous(among) if among.len() == 2 => "both match ",
            Failure::Ambiguous(_) => "all match ",
        });
        // Type arguments none of the alternatives takes (`NoMatchingOverload` of a `PolyProto`).
        if !explicit.is_empty() {
            let shown: Vec<String> = explicit.iter().map(|&t| self.show(t)).collect();
            out.push_str(&format!("type arguments [{}] and ", shown.join(", ")));
        }
        match lists.iter().position(|l| !l.using) {
            Some(li) => {
                let mut described: Vec<String> = Vec::new();
                for (j, arg) in lists[li].args.iter().enumerate() {
                    let known = infos.get(li).and_then(|i| i.as_ref()).and_then(|i| i.types[j]).or(match arg {
                        ArgSrc::Typed(_, t) | ArgSrc::Named(_, _, t) => Some(*t),
                        _ => None,
                    });
                    described.push(match known {
                        Some(t) => {
                            let t = self.solve_bounded_in(t);
                            self.show(t)
                        }
                        None => "<?>".to_string(),
                    });
                }
                out.push_str(&format!("arguments ({})", described.join(", ")));
            }
            None => {
                let exp = match (self.concrete_expected(expected), selection) {
                    (Some(t), _) => self.show(t),
                    // A `SelectionProto` as dotty shows it, its ignored member prototype a `?`.
                    (None, Some(name)) => {
                        let name = self.name_str(name).to_string();
                        let gap = if name.ends_with(|c: char| c.is_alphanumeric() || c == '_') { "" } else { " " };
                        format!("?{{ {}{}: ? }}", name, gap)
                    }
                    (None, None) => "Any".to_string(),
                };
                out.push_str(&format!("expected type {}", exp));
            }
        }
        if refinements && matches!(failure, Failure::Ambiguous(_)) {
            out.push_str("\n\nNote: Overloaded definitions introduced by refinements cannot be resolved");
        }
        out
    }

    pub(super) fn method_description_of(&self, sym: SymId) -> String {
        let info = self.syms.sym(sym);
        match info.owner {
            Owner::Class(c) if info.name == names::INIT => {
                format!("constructor {} in {}", self.name_str(self.syms.class(c).name), self.class_description(c))
            }
            Owner::Class(c) => format!("method {} in {}", self.name_str(info.name), self.class_description(c)),
            _ => format!("method {}", self.name_str(info.name)),
        }
    }
}

/// The classes below each class, which `suffix_clashing_roots` asks for every set merged after
/// the final passes: the classes entered since the last question are indexed then, and a class
/// not yet complete, whose base types may still grow, is looked at anew each time.
#[derive(Default)]
pub struct SubclassIndex {
    /// How far the shared region's classes and the worker's own were indexed.
    scanned_shared: usize,
    scanned_own: usize,
    below: FxMap<ClassId, Vec<ClassId>>,
    incomplete: Vec<ClassId>,
    /// The classes `Desugar.classDef` gives, which a class's leading bases (`rule_prefix`) are
    /// and which are not indexed there: below one of them a scan answers.
    pub unindexed: Vec<ClassId>,
}

impl SubclassIndex {
    fn index(&mut self, syms: &Symbols, d: ClassId) {
        let info = syms.class(d);
        for &(b, _) in &info.base_types[1 + info.rule_prefix as usize..] {
            // A base without members (`java.io.Serializable`) owns no root declaration.
            if b != d && syms.class(b).names_mask != 0 && !self.unindexed.contains(&b) {
                let ds = self.below.entry(b).or_default();
                if ds.last() != Some(&d) {
                    ds.push(d);
                }
            }
        }
    }

    /// Per class of `owners`, the classes that have it among their base types, in the order of
    /// their ids.
    fn below(&mut self, syms: &Symbols, owners: &[ClassId]) -> FxMap<ClassId, Vec<ClassId>> {
        let complete = |d: ClassId| syms.class(d).state() == Completion::Done;
        // The shared region's classes, then the worker's own: what was added since the last
        // scan of each.
        let shared = syms.classes.shared_len();
        let base = syms.classes.own_base() as usize;
        let own = base + syms.classes.own().len();
        let fresh = (self.scanned_shared..shared).chain(self.scanned_own.max(base)..own);
        for d in fresh {
            let d = ClassId(d as u32);
            if complete(d) {
                self.index(syms, d);
            } else {
                self.incomplete.push(d);
            }
        }
        self.scanned_shared = shared;
        self.scanned_own = own;
        let mut incomplete = std::mem::take(&mut self.incomplete);
        incomplete.retain(|&d| {
            if complete(d) {
                self.index(syms, d);
                false
            } else {
                true
            }
        });
        let mut out: FxMap<ClassId, Vec<ClassId>> = FxMap::default();
        for &rc in owners {
            if self.unindexed.contains(&rc) {
                let mut ds: Vec<ClassId> = (0..shared).chain(base..own).map(|d| ClassId(d as u32)).filter(|&d| d != rc && syms.class(d).base_types.iter().any(|&(b, _)| b == rc)).collect();
                ds.sort_unstable();
                out.insert(rc, ds);
                continue;
            }
            let mut ds = self.below.get(&rc).cloned().unwrap_or_default();
            ds.extend(incomplete.iter().copied().filter(|&d| d != rc && syms.class(d).base_types.iter().any(|&(b, _)| b == rc)));
            ds.sort_unstable();
            ds.dedup();
            out.insert(rc, ds);
        }
        self.incomplete = incomplete;
        out
    }
}

/// The prototype `value_type` normalizes an alternative under (`ProtoTypes.normalize`'s `pt`): an
/// expected type, the selection of a member, or an application's result (no normalization past
/// the applied lists).
#[derive(Clone, Copy)]
enum Norm {
    Expected(TypeId),
    Selected(Name),
    Applied,
}
