//! `TType`, a type as TASTy states it, onto `TypeId`. What `Type` cannot state becomes a
//! `Type::Blocked` carrying the shape and spelling, so that a signature always loads and a
//! use of it reports what it met.

use super::super::resolve::{TermRef, TypeRef};
use super::super::Worker;
use crate::intern::Name;
use crate::symbols::*;
use crate::tasty::shapes::{function_class, Shape};
use crate::tasty::show::Printer;
use crate::tasty::tree::{Addr, Const, Decoder, LambdaKind, LocalKind, TType};
use crate::symbols::{ClauseSig, MethodSig, ParamSig};
use crate::tasty::TastyFile;
use crate::types::*;

pub struct MapCx {
    pub file: u32,
    /// The type lambdas being mapped, innermost last, for `ParamRef`.
    pub(super) binders: Vec<(Addr, Vec<TParamId>)>,
    /// The method types of refinements being mapped, innermost last, with their parameters'
    /// addresses and symbols: a type names a parameter by a `ParamRef` to the binder, a type
    /// tree by a `LocalTerm` to the parameter's definition (`c.T` of `(c: Ctx) => c.T`).
    term_binders: Vec<(Addr, Vec<(Addr, SymId)>)>,
    /// How many arguments the type constructor being mapped is applied to, which gives a
    /// Java class its arity.
    applied_to: Option<usize>,
    /// The recursive types being mapped, innermost last, by address: a `RECthis` (or a
    /// refinement tree's own `this`) is `RecThis` of its index from the end.
    recs: Vec<Addr>,
    /// The vals of the refinements on a recursive type's spine, by its address and their name:
    /// made where a path through the self names one first (`a.type` before or after `val a`),
    /// and taken by the member where it is mapped.
    rec_vals: Vec<(Addr, Name, SymId)>,
    /// The recursive type whose spine the refinement being mapped is on, if any.
    spine_rec: Option<Addr>,
    /// The recursive types being mapped, by address, with the parent their refined chain
    /// refines and the names of the vals and methods the chain's refinements declare: a path
    /// through the self to another name selects the parent's member (`RecThis.a` of `P`'s `a`).
    rec_parents: Vec<(Addr, TType, Vec<Name>)>,
}

/// The recursive type a prefix is the self reference of: `RECthis`, or a refinement tree's own
/// `THIS`.
fn rec_self(prefix: &TType) -> Option<Addr> {
    match prefix {
        TType::RecThis(addr) => Some(*addr),
        TType::This(inner) => match &**inner {
            TType::RecThis(addr) => Some(*addr),
            _ => None,
        },
        _ => None,
    }
}

/// Whether the term path `t` selects down from a recursive type's self (`a.b` over `RECthis`, or
/// over the open refinement tree's `this`), however many selections above it.
fn through_rec_self(t: &TType) -> bool {
    match t {
        TType::TermRef(p, _) | TType::LocalTerm(_, Some(p)) => rec_self(p).is_some() || through_rec_self(p),
        _ => false,
    }
}

impl MapCx {
    pub fn new(file: u32) -> MapCx {
        MapCx { file, binders: Vec::new(), term_binders: Vec::new(), applied_to: None, recs: Vec::new(), rec_vals: Vec::new(), spine_rec: None, rec_parents: Vec::new() }
    }

    /// The `RecThis` of the recursive type at `addr`, where it is being mapped.
    fn rec_this(&self, addr: Addr) -> Option<Type> {
        let at = self.recs.iter().rposition(|&a| a == addr)?;
        Some(Type::RecThis((self.recs.len() - 1 - at) as u32))
    }
}

/// Where a qualified prefix leads: a package, or a class whose members it names (an object on
/// a static path, or the class of a `C.this`).
pub(super) enum Scope {
    Pkg(PkgId),
    Class(ClassId),
}

/// How many type arguments a type parameter takes, read off its bounds.
pub fn hk_arity(info: &TType) -> u8 {
    match info {
        TType::Bounds(_, hi) => hk_arity(hi),
        TType::Lambda { kind: LambdaKind::Type, params, .. } => params.len() as u8,
        _ => 0,
    }
}

/// Whether `t` is annotated with `scala.annotation.internal.RuntimeChecked` at its top: the
/// annotation's class by its full name (dotty's `defn.RuntimeCheckedAnnot`, which
/// `Checking.checkIrrefutable` tests), a class of that simple name elsewhere being another.
pub fn runtime_checked_annot(tasty: &TastyFile, t: &TType) -> bool {
    let TType::Annotated(_, annot) = t else { return false };
    is_runtime_checked(tasty, annot)
}

/// Whether the annotation `annot` (its tree's type) is `scala.annotation.internal.RuntimeChecked`.
pub fn is_runtime_checked(tasty: &TastyFile, annot: &TType) -> bool {
    let class = match annot {
        TType::Applied(tycon, _) => &**tycon,
        other => other,
    };
    match class {
        TType::TypeRef(prefix, n) => {
            matches!(&**prefix, TType::Package(p) if tasty.name(*p).to_string() == "scala.annotation.internal") && tasty.simple(*n) == Some("RuntimeChecked")
        }
        _ => false,
    }
}

/// The element type of a repeated parameter's type, `T*` written as `Seq[T] @Repeated` or as
/// `<repeated>[T]`.
pub fn repeated_element<'t>(tasty: &TastyFile, t: &'t TType) -> Option<&'t TType> {
    match t {
        TType::Annotated(u, annot) => {
            let name = match &**annot {
                TType::TypeRef(_, n) => tasty.simple(*n),
                TType::Applied(tycon, _) => match &**tycon {
                    TType::TypeRef(_, n) => tasty.simple(*n),
                    _ => None,
                },
                _ => None,
            };
            if name != Some("Repeated") {
                return None;
            }
            match &**u {
                TType::Applied(_, args) if args.len() == 1 => Some(&args[0]),
                _ => None,
            }
        }
        TType::Applied(tycon, args) if args.len() == 1 => match &**tycon {
            TType::TypeRef(prefix, n) if tasty.simple(*n) == Some("<repeated>") && is_scala_pkg(tasty, prefix) => Some(&args[0]),
            _ => None,
        },
        _ => None,
    }
}

fn is_scala_pkg(tasty: &TastyFile, t: &TType) -> bool {
    match t {
        TType::Package(p) => tasty.simple(*p) == Some("scala"),
        TType::This(inner) => is_scala_pkg(tasty, inner),
        _ => false,
    }
}

/// The first blocked type inside `t`.
pub fn first_blocked(types: &TypeStore, t: TypeId) -> Option<BlockedId> {
    match types.get(t) {
        Type::Blocked(b) => Some(b),
        Type::Class(_, args) | Type::AppParam(_, args) | Type::AppVar(_, args) => {
            types.items(args).iter().find_map(|&a| first_blocked(types, a))
        }
        Type::Lambda(_, body) => first_blocked(types, body),
        Type::Union(a, b, _) | Type::Inter(a, b) => first_blocked(types, a).or_else(|| first_blocked(types, b)),
        _ => None,
    }
}

impl<'a> Worker<'a> {
    /// A type in a value position.
    pub(super) fn map_type(&mut self, cx: &mut MapCx, t: &TType) -> TypeId {
        let mapped = self.map_type_ctor(cx, t);
        if let Type::Ctor(c) = self.types.get(mapped) {
            let n = self.class_arity(c);
            let args = vec![ERROR; n];
            return self.applied_class(c, &args);
        }
        mapped
    }

    /// A pickled declared type (a parameter's, a result's, a bound, an alias's right-hand side)
    /// mapped by `map`, with its declared view (`MethodSig::declared`) where the mapping loses
    /// what the declaration states for the erasure (`declared_lost`), as the source's resolution
    /// keeps it (`Worker::declared_view`); `NO_TYPE` elsewhere.
    pub(in crate::typer) fn map_declared(&mut self, cx: &mut MapCx, t: &TType, map: impl FnOnce(&mut Self, &mut MapCx) -> TypeId) -> (TypeId, TypeId) {
        let outer = std::mem::replace(&mut self.declared_lost, false);
        let mapped = map(self, cx);
        let lost = std::mem::replace(&mut self.declared_lost, outer);
        if !lost {
            return (mapped, crate::tir::NO_TYPE);
        }
        (mapped, self.declared_ttype(cx, t))
    }

    /// `t` mapped with its unions kept as written and its references to an alias that declares a
    /// view as the alias.
    fn declared_ttype(&mut self, cx: &mut MapCx, t: &TType) -> TypeId {
        match t {
            TType::Or(a, b) => {
                let (x, y) = (self.declared_ttype(cx, a), self.declared_ttype(cx, b));
                self.types.mk(Type::Union(x, y, UnionKind::Hard))
            }
            TType::And(a, b) => {
                let (x, y) = (self.declared_ttype(cx, a), self.declared_ttype(cx, b));
                self.types.mk(Type::Inter(x, y))
            }
            // A refinement over its parent's view, its members as mapped.
            TType::Refined(parent, _) => {
                let refined = self.map_type(cx, t);
                let (sem, view) = (self.map_type(cx, parent), self.declared_ttype(cx, parent));
                if sem == view {
                    return refined;
                }
                let mut chain = Vec::new();
                let mut at = refined;
                while let Type::Refined(p, r) = self.types.get(at) {
                    chain.push(r);
                    at = p;
                }
                chain.iter().rev().fold(view, |out, &r| self.types.mk(Type::Refined(out, r)))
            }
            TType::Annotated(u, _) | TType::ByName(u) | TType::Alias(u) | TType::BoundedAlias(_, u) => self.declared_ttype(cx, u),
            _ => {
                let outer = self.declared_alias_hit.take();
                let mapped = self.map_type(cx, t);
                let hit = std::mem::replace(&mut self.declared_alias_hit, outer);
                match (t, hit) {
                    (TType::TypeRef(..), Some(a)) => self.types.mk(Type::Alias(a, EMPTY_LIST)),
                    _ => mapped,
                }
            }
        }
    }

    /// A type that may be a bare type constructor: an argument of a higher-kinded parameter or
    /// the right-hand side of an alias. A Java class or package the type names is not read:
    /// the class becomes a placeholder, the package a sub-package.
    pub(super) fn map_type_ctor(&mut self, cx: &mut MapCx, t: &TType) -> TypeId {
        let file = self.loaded_file(cx).file_id;
        let asking_file = std::mem::replace(&mut self.env.file, file);
        let mapped = self.map_type_ctor_in(cx, t);
        self.env.file = asking_file;
        mapped
    }

    /// The class of a pickled annotation, its tree's type (a class's reference, applied where the
    /// class takes type arguments) as `Annotations.annotClass` reads it (`annotation_type_class`).
    fn loaded_annotation_class(&mut self, cx: &mut MapCx, annot: &TType) -> Option<ClassId> {
        let class = match annot {
            TType::Applied(tycon, _) => &**tycon,
            other => other,
        };
        let t = self.map_type_ctor(cx, class);
        self.annotation_type_class(t)
    }

    fn map_type_ctor_in(&mut self, cx: &mut MapCx, t: &TType) -> TypeId {
        match t {
            TType::Package(_) => self.blocked(cx, Shape::Unknown, t),
            TType::TypeRef(prefix, n) => self.map_type_ref(cx, prefix, *n, t),
            TType::TermRef(..) | TType::LocalTerm(..) => match self.path_singleton(cx, t) {
                Some(ty) => ty,
                None => self.blocked(cx, Shape::Singleton, t),
            },
            TType::LocalType(addr, prefix) => self.map_local_type(cx, *addr, prefix.as_deref(), t),
            TType::This(inner) => match self.loaded_this_class(cx, inner) {
                Some(c) => self.this_prefix(c),
                None => self.blocked(cx, Shape::Singleton, t),
            },
            TType::Applied(tycon, args) => self.map_applied(cx, tycon, args, t),
            TType::Bounds(..) => WILD,
            TType::Alias(a) | TType::BoundedAlias(_, a) => self.map_type_ctor(cx, a),
            // `x.type & T`, scalac's cast of a `var` to what it holds: the singleton of a var
            // is no type, so the cast is to `T`.
            TType::And(a, b) => {
                if self.var_singleton(cx, a) {
                    return self.map_type(cx, b);
                }
                if self.var_singleton(cx, b) {
                    return self.map_type(cx, a);
                }
                let (x, y) = (self.map_type(cx, a), self.map_type(cx, b));
                self.types.inter(x, y)
            }
            TType::Or(a, b) => {
                let (x, y) = (self.map_type(cx, a), self.map_type(cx, b));
                self.declared_lost |= self.same_type(x, y);
                self.types.union(x, y)
            }
            TType::ByName(inner) => {
                let a = self.map_type(cx, inner);
                self.by_name_type(a)
            }
            // `T @RuntimeChecked` is the annotated type (an annotation under others included,
            // `T @RuntimeChecked @Mark`, as Types.scala 438-439's `hasAnnotation` recurses over
            // nested `AnnotatedType`s); any other annotation is dropped from the canonical type.
            // Under semantic typing every annotation is retained over the type, as
            // `TreeUnpickler.readType`'s ANNOTATEDtype arm makes `AnnotatedType(parent, ann)` of each,
            // a `CompactAnnotation` of its type or an `Annotation` of its tree (TreeUnpickler.scala
            // 427-433 at 3.8.4): its class, which TypeOps reads. The loader keeps the annotation's type
            // alone, so its arguments' types are none (tryInsertImplicitOnQualifier's layer reads the
            // tree whole).
            TType::Annotated(u, annot) => {
                let inner = self.map_type_ctor(cx, u);
                let tasty = self.tasty(cx.file);
                let t = if is_runtime_checked(&tasty, annot) && inner != ERROR && !matches!(self.types.get(inner), Type::Annotated(_)) {
                    self.types.mk(Type::Annotated(inner))
                } else {
                    inner
                };
                if self.semantic && t != ERROR {
                    if let Some(k) = self.loaded_annotation_class(cx, annot) {
                        return self.types.retained(t, Retention::Annot(k, EMPTY_LIST));
                    }
                }
                t
            }
            TType::Refined(parent, members) => {
                // `PolyFunction { def apply[A](a: A): A }` is a polymorphic function type; one
                // refining more than its `apply` (`; val tag: Int`) is a refinement as any other,
                // as the source's is.
                let poly = matches!(&**parent, TType::TypeRef(_, n) if self.tasty(cx.file).simple(*n) == Some("PolyFunction"));
                if poly {
                    if let Some(ty) = self.map_poly_function(cx, members) {
                        return ty;
                    }
                    if members.len() == 1 {
                        return self.blocked(cx, Shape::PolyFunction, t);
                    }
                }
                match self.map_refined(cx, parent, members) {
                    Some(ty) => ty,
                    None => self.blocked(cx, Shape::Refinement, t),
                }
            }
            // `RECtype` over a refined chain (or a refinement tree whose members name it), its
            // self references `RecThis`: closed over as the source's is (`RecType.closeOver`).
            TType::Rec(addr, body) => {
                let tasty = self.tasty(cx.file);
                let mut own = Vec::new();
                let mut chain: &TType = body;
                while let TType::Refined(p, members) = chain {
                    for (n, info) in members {
                        let is_type = matches!(info, Some(TType::Alias(_) | TType::Bounds(..) | TType::Lambda { kind: LambdaKind::Type, .. }));
                        if !is_type {
                            own.push(self.intern_name(&tasty, *n));
                        }
                    }
                    chain = p;
                }
                cx.rec_parents.push((*addr, chain.clone(), own));
                cx.recs.push(*addr);
                let outer_spine = cx.spine_rec.replace(*addr);
                let mapped = self.map_type(cx, body);
                cx.spine_rec = outer_spine;
                cx.recs.pop();
                cx.rec_parents.pop();
                cx.rec_vals.retain(|&(a, _, _)| a != *addr);
                if mapped == ERROR || self.types.contains_error(mapped) {
                    return mapped;
                }
                if self.types.refers_to_rec(mapped, 0) {
                    self.types.mk(Type::Rec(mapped))
                } else {
                    self.types.open_rec(mapped, ANY)
                }
            }
            TType::RecThis(addr) => match cx.rec_this(*addr) {
                Some(this) => self.types.mk(this),
                None => self.blocked(cx, Shape::Recursive, t),
            },
            TType::Super(..) => self.blocked(cx, Shape::SuperType, t),
            TType::Lambda { kind: LambdaKind::Type, binder, params, result } => {
                let tasty = self.tasty(cx.file);
                let ids: Vec<TParamId> = params
                    .iter()
                    .map(|p| {
                        let n = self.tasty_name(&tasty, tasty.source_name(p.name));
                        let id = self.syms.new_tparam(n, 0);
                        self.syms.tparams[id.idx()].arity = hk_arity(&p.info);
                        if p.addr != 0 {
                            self.loaded_tables_mut(cx).tparams.insert(p.addr, id);
                        }
                        id
                    })
                    .collect();
                cx.binders.push((*binder, ids.clone()));
                for (p, &id) in params.iter().zip(&ids) {
                    if let TType::Bounds(lo, hi) = &p.info {
                        let (l, h) = (self.map_type(cx, lo), self.map_type(cx, hi));
                        let info = &mut self.syms.tparams[id.idx()];
                        info.lower = l;
                        info.upper = h;
                    }
                }
                let body = self.map_type_ctor(cx, result);
                cx.binders.pop();
                let ps: Vec<TypeId> = ids.iter().map(|&p| self.types.param(p)).collect();
                let l = self.types.list(&ps);
                // `[A] =>> List[A]`, the eta-expanded form TASTy gives a type constructor
                // argument, is `List`. teq's products write a constructor as itself, a lambda
                // only where the typer held one (an alias's, `type F[A] = List[A]` passed as `F`),
                // which stays the lambda it was.
                let loaded = self.loaded.as_ref().unwrap();
                let product = loaded.cp.is_products(loaded.file(cx.file).cp);
                match self.types.get(body) {
                    Type::Class(c, args) if args == l && !product => self.ctor_of(c),
                    Type::AppParam(p, args) if args == l && !product => self.types.param(p),
                    _ => self.types.mk(Type::Lambda(l, body)),
                }
            }
            TType::Lambda { .. } => self.blocked(cx, Shape::PolyFunction, t),
            TType::ParamRef(binder, num) => {
                let found = cx.binders.iter().rev().find(|(b, _)| b == binder).and_then(|(_, ps)| ps.get(*num as usize).copied());
                if let Some(p) = found {
                    return self.types.param(p);
                }
                let term = cx.term_binders.iter().rev().find(|(b, _)| b == binder).and_then(|(_, ps)| ps.get(*num as usize).map(|&(_, s)| s));
                match term {
                    Some(s) => self.types.mk(Type::Term(s)),
                    None => self.blocked(cx, Shape::Unknown, t),
                }
            }
            TType::Match { scrutinee, bound, cases } => self.map_match(cx, scrutinee, bound.as_deref(), cases, t),
            TType::MatchCase(..) => self.blocked(cx, Shape::Unknown, t),
            TType::Flexible(u) => self.map_type_ctor(cx, u),
            TType::Const(c) => {
                let tasty = self.tasty(cx.file);
                let value = match c {
                    Const::Int(v) | Const::Byte(v) | Const::Short(v) => LitVal::Int(*v),
                    Const::Long(v) => LitVal::Long(*v),
                    Const::Double(bits) => LitVal::Double(*bits),
                    Const::Float(bits) => LitVal::Float(*bits),
                    Const::Char(v) => LitVal::Char(*v as u16),
                    Const::Bool(b) => LitVal::Bool(*b),
                    Const::Str(n) => {
                        let text = tasty.name(*n);
                        LitVal::Str(self.interner.intern(&text))
                    }
                    // A class constant (`CLASSconst`), of the type `Class[T]` it widens to.
                    Const::Class(of) => {
                        let of = of.clone();
                        let t_of = self.map_type(cx, &of);
                        let Some(class) = self.java_lang_class("Class") else { return self.blocked(cx, Shape::ConstantType, t) };
                        LitVal::Class(self.applied_class(class, &[t_of]))
                    }
                    _ => return self.blocked(cx, Shape::ConstantType, t),
                };
                self.types.lit(value)
            }
            TType::Unknown(_) => self.blocked(cx, Shape::Unknown, t),
        }
    }

    fn loaded_file(&self, cx: &MapCx) -> &super::LoadedFile {
        self.loaded.as_ref().unwrap().file(cx.file)
    }

    fn loaded_tables(&self, cx: &MapCx) -> &super::FileTables {
        self.file_tables(cx.file)
    }

    fn loaded_tables_mut(&mut self, cx: &MapCx) -> &mut super::FileTables {
        &mut self.loaded_mut().tables[cx.file as usize]
    }

    fn blocked(&mut self, cx: &MapCx, shape: Shape, t: &TType) -> TypeId {
        let tasty = self.tasty(cx.file);
        let spelling = Printer::new(&tasty, false).ty(t);
        let description = format!("{}: {}", shape.describe(), spelling);
        self.loaded_mut().note_blocked(&description);
        self.types.blocked(&description)
    }

    fn self_type_of(&mut self, c: ClassId) -> TypeId {
        let targs: Vec<TypeId> = self.syms.class(c).tparams.clone().iter().map(|&p| self.types.param(p)).collect();
        self.types.class(c, &targs)
    }

    fn map_local_type(&mut self, cx: &mut MapCx, addr: Addr, prefix: Option<&TType>, t: &TType) -> TypeId {
        let lf = self.loaded_tables(cx);
        if let Some(&p) = lf.tparams.get(&addr) {
            return self.types.param(p);
        }
        if let Some(&c) = lf.classes.get(&addr) {
            if self.is_inner_class(c) {
                let through = match prefix {
                    Some(p) => self.prefix_type(cx, p),
                    None => match self.syms.class(c).owner {
                        Owner::Class(o) => Some(self.this_prefix(o)),
                        _ => None,
                    },
                };
                if let Some(ty) = through.and_then(|p| self.inner_class_through(c, p)) {
                    return ty;
                }
            }
            return self.class_ref(c);
        }
        if let Some(&a) = lf.aliases.get(&addr) {
            let (abstract_member, owner, name) = {
                let info = &self.syms.aliases[a.idx()];
                (info.is_abstract(), info.owner, info.name)
            };
            if !abstract_member {
                // An alias a base class declares over its parameters, seen from a subclass.
                if let (Some(TType::This(inner)), Owner::Class(o)) = (prefix, owner) {
                    if let Some(c) = self.loaded_this_class(cx, inner).filter(|&c| c != o) {
                        let through = self.this_prefix(c);
                        if let Some(ty) = self.member_type(through, name) {
                            return ty;
                        }
                    }
                }
                return self.type_ref_to_type(TypeRef::Alias(a), crate::source::Span::default(), false);
            }
        }
        let tasty = self.tasty(cx.file);
        // A type variable of a body's pattern that the case does not name, inside a type the
        // converter hands over whole (`HashMap[E, _$3]#HashKeySet`): a wildcard.
        if Decoder::new(&tasty).tag_at(addr) == crate::tasty::tags::BIND {
            return WILD;
        }
        // A refinement tree's member named by its definition through the refinement's `this`.
        if let Some(this) = prefix.and_then(rec_self).and_then(|a| cx.rec_this(a)) {
            if let Some(n) = Decoder::new(&tasty).name_at(addr) {
                let name = self.intern_name(&tasty, n);
                let this = self.types.mk(this);
                return self.types.mk(Type::Member(this, name));
            }
        }
        let kind = Decoder::new(&tasty).local_type_kind(addr);
        let shape = match kind {
            LocalKind::AbstractMember => match prefix {
                Some(TType::TermRef(..)) | Some(TType::LocalTerm(..)) => Shape::PathDependent,
                _ => Shape::TypeMember,
            },
            LocalKind::TypeParam => Shape::Unknown,
            _ => Shape::Unknown,
        };
        if kind == LocalKind::AbstractMember {
            if let (Some(p), Some(n)) = (prefix, Decoder::new(&tasty).name_at(addr)) {
                let name = self.intern_name(&tasty, n);
                if let Some(prefix_ty) = self.prefix_type(cx, p) {
                    if let Some(ty) = self.member_type(prefix_ty, name) {
                        return ty;
                    }
                }
            }
        }
        self.blocked(cx, shape, t)
    }

    /// `S match { case P => T ... }` from a library: each case's binders become type parameters
    /// registered by the address of their `BIND`, which the pattern and the body name.
    fn map_match(&mut self, cx: &mut MapCx, scrutinee: &TType, bound: Option<&TType>, cases: &[crate::tasty::tree::TMatchCase], t: &TType) -> TypeId {
        let s = self.map_type(cx, scrutinee);
        let b = bound.map_or(ANY, |b| self.map_type(cx, b));
        let mut out = Vec::with_capacity(cases.len());
        for c in cases {
            let tasty = self.tasty(cx.file);
            let mut ids: Vec<TParamId> = c
                .binders
                .iter()
                .map(|&(addr, name, _)| {
                    let n = self.lname(&tasty, name);
                    let id = self.syms.new_tparam(n, 0);
                    self.loaded_tables_mut(cx).tparams.insert(addr, id);
                    id
                })
                .collect();
            for ((_, _, bounds), &id) in c.binders.iter().zip(&ids) {
                if let Some(info) = bounds {
                    self.set_tparam_bounds(cx, id, info);
                }
            }
            if let Some((binder, params)) = &c.lambda {
                let lambda_ids: Vec<TParamId> = params
                    .iter()
                    .map(|p| {
                        let n = self.lname(&tasty, p.name);
                        let id = self.syms.new_tparam(n, 0);
                        self.syms.tparams[id.idx()].arity = hk_arity(&p.info);
                        id
                    })
                    .collect();
                cx.binders.push((*binder, lambda_ids.clone()));
                for (p, &id) in params.iter().zip(&lambda_ids) {
                    self.set_tparam_bounds(cx, id, &p.info);
                }
                ids.extend(lambda_ids);
            }
            let pattern = self.map_type(cx, &c.pattern);
            let body = self.map_type(cx, &c.body);
            if c.lambda.is_some() {
                cx.binders.pop();
            }
            let binders: Vec<TypeId> = ids.iter().map(|&p| self.types.param(p)).collect();
            let binders = self.types.list(&binders);
            out.push(MatchCase { binders, pattern, body });
        }
        if out.is_empty() {
            return self.blocked(cx, Shape::MatchType, t);
        }
        self.types.match_type(s, &out, b)
    }

    /// The class of a `C.this`.
    fn loaded_this_class(&mut self, cx: &mut MapCx, inner: &TType) -> Option<ClassId> {
        match inner {
            TType::LocalType(addr, _) => self.loaded_tables(cx).classes.get(addr).copied(),
            TType::TypeRef(..) => {
                // The class whatever its prefix (`classSymbol` of a `TypeRef(p, C)`).
                let ty = self.map_type_ctor(cx, inner);
                match self.types.get(ty) {
                    Type::Ctor(c) => Some(c),
                    Type::Lambda(_, body) => self.types.named_class(body),
                    _ => self.types.named_class(ty),
                }
            }
            _ => None,
        }
    }

    /// The prefix a type member is seen through: `C.this`, a path, or a class type for a
    /// projection.
    fn prefix_type(&mut self, cx: &mut MapCx, prefix: &TType) -> Option<TypeId> {
        match prefix {
            TType::This(inner) => {
                let c = self.loaded_this_class(cx, inner)?;
                Some(self.this_prefix(c))
            }
            TType::TermRef(..) | TType::LocalTerm(..) | TType::ParamRef(..) => self.path_singleton(cx, prefix),
            TType::RecThis(addr) => cx.rec_this(*addr).map(|this| self.types.mk(this)),
            TType::Rec(..) => None,
            other => {
                // A class through a prefix (`o.Inner[A]#T`, dotty's `TypeRef(o, Inner)`) is a
                // prefix with its own: the member is seen from it.
                let ty = self.map_type(cx, other);
                let ty = self.deref_alias(ty);
                match self.types.get(ty) {
                    Type::Class(..) | Type::Nested(..) | Type::Refined(..) | Type::Rec(_) => Some(ty),
                    _ => None,
                }
            }
        }
    }

    /// `T { type A = X; def m: R }`: the parent refined member by member; a term member gets a
    /// symbol carrying its signature. None for a member of a shape teq does not read.
    fn map_refined(&mut self, cx: &mut MapCx, parent: &TType, members: &[(u32, Option<TType>)]) -> Option<TypeId> {
        // The parent stays on the spine; the members' types are off it.
        let spine = cx.spine_rec;
        let mut t = self.map_type(cx, parent);
        if self.types.contains_error(t) {
            return None;
        }
        let tasty = self.tasty(cx.file);
        let file_id = self.loaded_file(cx).file_id;
        cx.spine_rec = None;
        let mapped = self.map_refined_members(cx, &tasty, file_id, spine, members, &mut t);
        cx.spine_rec = spine;
        mapped.map(|_| t)
    }

    /// The val `name` of the refinements on the spine of the recursive type at `addr`: the one a
    /// path or the member made first, else a fresh one.
    fn rec_val(&mut self, cx: &mut MapCx, addr: Addr, name: Name, file_id: crate::source::FileId) -> SymId {
        if let Some(&(_, _, s)) = cx.rec_vals.iter().find(|&&(a, n, _)| a == addr && n == name) {
            return s;
        }
        let sym = self.syms.new_sym(name, SymKind::Val, crate::ast::mods::ABSTRACT, Owner::Local, file_id, None, crate::source::Span::default());
        cx.rec_vals.push((addr, name, sym));
        sym
    }

    fn map_refined_members(&mut self, cx: &mut MapCx, tasty: &std::sync::Arc<crate::tasty::TastyFile>, file_id: crate::source::FileId, spine: Option<Addr>, members: &[(u32, Option<TType>)], t: &mut TypeId) -> Option<()> {
        for (n, info) in members {
            let name = self.intern_name(tasty, *n);
            let info = info.as_ref()?;
            let r = match info {
                TType::Alias(a) => Refinement::Alias(name, self.map_type_ctor(cx, a)),
                TType::Bounds(lo, hi) => Refinement::Bounds(name, self.map_bound(cx, lo, false), self.map_bound(cx, hi, true)),
                TType::Lambda { kind: LambdaKind::Type, result, .. } => match &**result {
                    TType::Bounds(..) => Refinement::Bounds(name, self.map_bound(cx, info, false), self.map_bound(cx, info, true)),
                    _ => Refinement::Alias(name, self.map_type_ctor(cx, info)),
                },
                TType::ByName(ret) => {
                    let ty = self.map_type(cx, ret);
                    let sym = self.syms.new_sym(name, SymKind::Def, crate::ast::mods::ABSTRACT, Owner::Local, file_id, None, crate::source::Span::default());
                    let mut s = self.syms.sym_mut(sym);
                    s.sig = Some(std::sync::Arc::new(MethodSig::value(ty)));
                    s.state().set(Completion::Done);
                    Refinement::Term(name, sym, self.types.list(&[ty]))
                }
                TType::Lambda { kind: LambdaKind::Method | LambdaKind::Poly, .. } => self.map_refined_method(cx, name, info)?,
                other => {
                    let ty = self.map_type(cx, other);
                    let sym = match spine {
                        Some(addr) => self.rec_val(cx, addr, name, file_id),
                        None => self.syms.new_sym(name, SymKind::Val, crate::ast::mods::ABSTRACT, Owner::Local, file_id, None, crate::source::Span::default()),
                    };
                    let mut s = self.syms.sym_mut(sym);
                    s.sig = Some(std::sync::Arc::new(MethodSig::value(ty)));
                    s.state().set(Completion::Done);
                    let r = self.types.refine(Refinement::Val(name, sym, ty));
                    *t = self.types.mk(Type::Refined(*t, r));
                    continue;
                }
            };
            let r = self.types.refine(r);
            *t = self.types.mk(Type::Refined(*t, r));
        }
        Some(())
    }

    /// A refinement's method, `def run(c: Ctx)(x: c.T): c.T` or `def run[A](a: A): a.type`: a
    /// symbol carrying its signature, the type parameters bound while the clauses map and each
    /// clause's parameters from its own parameter types on. None for a shape teq does not read.
    fn map_refined_method(&mut self, cx: &mut MapCx, name: Name, info: &TType) -> Option<Refinement> {
        let file_id = self.loaded_file(cx).file_id;
        let (tparams, mut cur) = match info {
            TType::Lambda { kind: LambdaKind::Poly, binder, params, result } => (self.map_lambda_tparams(cx, *binder, params), &**result),
            _ => (Vec::new(), info),
        };
        let mark = (cx.binders.len(), cx.term_binders.len());
        if !tparams.is_empty() {
            let TType::Lambda { kind: LambdaKind::Poly, binder, .. } = info else { unreachable!() };
            cx.binders.push((*binder, tparams.clone()));
        }
        let mut clauses = Vec::new();
        while let TType::Lambda { kind: LambdaKind::Method, binder, params, result } = cur {
            clauses.push(self.map_clause(cx, *binder, params));
            cur = result;
        }
        let ret = if matches!(cur, TType::Lambda { .. }) { None } else { Some(self.map_type(cx, cur)) };
        cx.binders.truncate(mark.0);
        cx.term_binders.truncate(mark.1);
        let ret = ret?;
        let sym = self.syms.new_sym(name, SymKind::Def, crate::ast::mods::ABSTRACT, Owner::Local, file_id, None, crate::source::Span::default());
        let sig = MethodSig { tparams, clauses, ret, declared: crate::tir::NO_TYPE };
        let l = self.sig_types(&sig);
        let mut s = self.syms.sym_mut(sym);
        s.sig = Some(std::sync::Arc::new(sig));
        s.state().set(Completion::Done);
        Some(Refinement::Term(name, sym, l))
    }

    /// A method type's clause: its parameters' symbols, in scope (`term_binders`) for their
    /// own types, `(c: Ctx, x: c.T)`, and after them until the caller takes them out.
    fn map_clause(&mut self, cx: &mut MapCx, binder: Addr, params: &[crate::tasty::tree::TParam]) -> ClauseSig {
        let tasty = self.tasty(cx.file);
        let file_id = self.loaded_file(cx).file_id;
        let syms: Vec<(Name, SymId)> = params
            .iter()
            .map(|p| {
                let pname = self.intern_name(&tasty, p.name);
                (pname, self.syms.new_sym(pname, SymKind::Param, 0, Owner::Local, file_id, None, crate::source::Span::default()))
            })
            .collect();
        cx.term_binders.push((binder, params.iter().zip(&syms).map(|(tp, &(_, s))| (tp.addr, s)).collect()));
        let mut ps = Vec::with_capacity(params.len());
        for (p, &(pname, psym)) in params.iter().zip(&syms) {
            let (ty, by_name, repeated) = match &p.info {
                TType::ByName(inner) => (self.map_type(cx, inner), true, false),
                other => match repeated_element(&tasty, other) {
                    Some(elem) => (self.map_type(cx, elem), false, true),
                    None => (self.map_type(cx, other), false, false),
                },
            };
            let mut s = self.syms.sym_mut(psym);
            s.sig = Some(std::sync::Arc::new(MethodSig::value(ty)));
            s.state().set(Completion::Done);
            ps.push(ParamSig { name: pname, ty, by_name, repeated, has_default: false, sym: psym });
        }
        let flags = params.first().map(|p| p.flags);
        let is_using = flags.map_or(false, |f| f.has(crate::tasty::tags::GIVEN));
        let is_implicit = flags.map_or(false, |f| f.has(crate::tasty::tags::IMPLICIT));
        ClauseSig { params: ps, is_using, is_implicit }
    }

    /// A polymorphic method type's type parameters, their bounds mapped with them in scope.
    fn map_lambda_tparams(&mut self, cx: &mut MapCx, binder: Addr, params: &[crate::tasty::tree::TParam]) -> Vec<TParamId> {
        let tasty = self.tasty(cx.file);
        let ids: Vec<TParamId> = params
            .iter()
            .map(|p| {
                let n = self.intern_name(&tasty, tasty.source_name(p.name));
                let id = self.syms.new_tparam(n, 0);
                self.syms.tparams[id.idx()].arity = hk_arity(&p.info);
                if p.addr != 0 {
                    self.loaded_tables_mut(cx).tparams.insert(p.addr, id);
                }
                id
            })
            .collect();
        cx.binders.push((binder, ids.clone()));
        for (p, &id) in params.iter().zip(&ids) {
            if let TType::Bounds(lo, hi) = &p.info {
                let (l, h) = (self.map_type(cx, lo), self.map_type(cx, hi));
                let info = &mut self.syms.tparams[id.idx()];
                info.lower = l;
                info.upper = h;
            }
        }
        cx.binders.pop();
        ids
    }

    /// The std package of a Java class that scala-library's `scala` package object aliases
    /// (`scala.package.Throwable` is `java.lang.Throwable`), when the std binds and defines it.
    fn scala_package_java_alias(&mut self, pkg: PkgId, name: Name) -> Option<PkgId> {
        if pkg != self.b.scala_pkg || !self.std_binds() {
            return None;
        }
        let to = SCALA_PACKAGE_JAVA_ALIASES.iter().find(|(n, _)| *n == self.interner.get(name)).map(|(_, to)| *to)?;
        let mut target = ROOT_PKG;
        for seg in to.split('.') {
            let n = self.interner.intern(seg);
            target = self.syms.entry_at(target, n).and_then(|e| e.pkg)?;
        }
        match self.pkg_type_with_java(target, name, false)? {
            TypeRef::Class(c) if !self.in_jar(self.syms.class(c).file) => Some(target),
            TypeRef::Alias(a) if !self.in_jar(self.syms.aliases[a.idx()].file) => Some(target),
            _ => None,
        }
    }

    fn class_ref(&mut self, c: ClassId) -> TypeId {
        let c = self.loaded.as_ref().unwrap().builtin_of.get(&c).copied().unwrap_or(c);
        if self.class_arity(c) == 0 {
            self.types.class(c, &[])
        } else {
            self.ctor_of(c)
        }
    }

    fn map_type_ref(&mut self, cx: &mut MapCx, prefix: &TType, n: u32, t: &TType) -> TypeId {
        let tasty = self.tasty(cx.file);
        // scalac's alias of `java.lang.Object` where a Java member takes or gives one, in its
        // `<special-ops>` package: `Any`, so that a boxed value passes, as the class files'
        // `Object` is read.
        if tasty.simple(n) == Some("<FromJavaObject>") && matches!(prefix, TType::Package(p) if tasty.simple(*p) == Some("<special-ops>")) {
            return ANY;
        }
        // `p.package.T` is the package object's alias of what the std defines as `p.T` itself,
        // and binds there when the std is present.
        if let TType::TermRef(pkg, obj) = prefix {
            let package_object = matches!(&**pkg, TType::Package(_)) && is_package_object_name(tasty.simple(tasty.source_name(*obj)));
            if package_object {
                let TType::Package(p) = &**pkg else { unreachable!() };
                let name = self.intern_name(&tasty, n);
                let pkg_id = self.resolve_package(cx, *p);
                let std_defined = match self.pkg_type_with_java(pkg_id, name, false) {
                    Some(TypeRef::Class(c)) => !self.in_jar(self.syms.class(c).file),
                    Some(TypeRef::Alias(a)) => !self.in_jar(self.syms.aliases[a.idx()].file),
                    _ => false,
                };
                if std_defined {
                    return self.type_in_pkg(cx, pkg_id, name, t);
                }
                if let Some(java_pkg) = self.scala_package_java_alias(pkg_id, name) {
                    return self.type_in_pkg(cx, java_pkg, name, t);
                }
            }
        }
        if tasty.is_object_class(n) {
            let name = self.intern_name(&tasty, tasty.source_name(n));
            return match self.object_in(cx, prefix, name) {
                Some(c) => self.types.class(c, &[]),
                None => self.blocked(cx, Shape::Singleton, t),
            };
        }
        // `({ type lambda[X, Y] = C[(X, Y)] })#lambda`, the type lambda spelt as a refinement:
        // the alias itself.
        if let TType::Refined(_, members) = prefix {
            let wanted = tasty.name(n);
            if let Some((_, Some(member))) = members.iter().find(|(m, _)| tasty.name(*m) == wanted) {
                return match member {
                    TType::Bounds(_, hi) => self.map_type_ctor(cx, hi),
                    other => self.map_type_ctor(cx, other),
                };
            }
        }
        // `TypeBox[L, H]#CAP` is scalac's capture of a wildcard `? >: L <: H`: what its upper
        // bound allows.
        if let (TType::Applied(box_ref, bounds), Some("CAP")) = (prefix, tasty.simple(n)) {
            if let (TType::TypeRef(box_prefix, box_name), [_, hi]) = (&**box_ref, bounds.as_slice()) {
                if tasty.simple(*box_name) == Some("TypeBox") && matches!(&**box_prefix, TType::Package(p) if tasty.name(*p) == "scala.runtime") {
                    return self.map_type(cx, hi);
                }
            }
        }
        let name = self.intern_name(&tasty, n);
        let package = match prefix {
            TType::Package(p) => Some(*p),
            TType::This(inner) => match &**inner {
                TType::Package(p) => Some(*p),
                _ => None,
            },
            _ => None,
        };
        if let Some(p) = package {
            let pkg = self.resolve_package(cx, p);
            return self.type_in_pkg(cx, pkg, name, t);
        }
        // A member of the recursive type being mapped, by its self reference: `RecThis.T`, as
        // the source makes it inside the refinement.
        if let Some(addr) = rec_self(prefix) {
            return match cx.rec_this(addr) {
                Some(this) => {
                    let this = self.types.mk(this);
                    self.types.mk(Type::Member(this, name))
                }
                None => self.blocked(cx, Shape::Recursive, t),
            };
        }
        // A member of a path down from the recursive type's self: `RecThis.a.T`, `RecThis.a.b.T`,
        // the full prefix mapped as dotty's reader builds it (`TYPEREF T` over `TERMREF`s over
        // `RECthis` or over the refinement tree's own `this`, `TreeUnpickler.readType`).
        if through_rec_self(prefix) {
            return match self.path_singleton(cx, prefix) {
                Some(path) => self.types.mk(Type::Member(path, name)),
                None => self.blocked(cx, Shape::Recursive, t),
            };
        }
        match prefix {
            other => match self.scope_of(cx, other) {
                Some(Scope::Class(c)) => {
                    let found = match self.member_type_of(c, name) {
                        Some(TypeRef::Alias(a)) if self.syms.aliases[a.idx()].is_abstract() => {
                            let prefix = self.this_prefix(c);
                            self.member_type(prefix, name).unwrap_or_else(|| self.blocked(cx, Shape::TypeMember, t))
                        }
                        // An alias a base class declares over its parameters (`K0.LiftP` for
                        // `Kind`'s) is seen through the prefix.
                        Some(TypeRef::Alias(a)) if self.syms.aliases[a.idx()].owner != Owner::Class(c) && self.syms.class(c).kind == ClassKind::Object => {
                            let prefix = self.this_prefix(c);
                            match self.member_type(prefix, name) {
                                Some(ty) => ty,
                                None => self.type_ref_to_type(TypeRef::Alias(a), crate::source::Span::default(), false),
                            }
                        }
                        // One a base class or the self type declares names that class's `this`,
                        // which is `c`'s here (`Impl.this.Type` in `Exs`'s `?<` read in `Impl`).
                        // Over the base class's parameters, what `c` extends it with (`Value`
                        // of `FiberRef[A]` in `PatchFiber[Value0]`).
                        Some(TypeRef::Alias(a)) if self.syms.aliases[a.idx()].owner != Owner::Class(c) => {
                            let prefix = self.this_prefix(c);
                            match self.member_type(prefix, name) {
                                Some(ty) => ty,
                                None => {
                                    let expanded = self.type_ref_to_type(TypeRef::Alias(a), crate::source::Span::default(), false);
                                    self.as_seen_from(expanded, prefix, c)
                                }
                            }
                        }
                        // An opaque type of a trait through an object deriving from it is the
                        // object's own (`HtmlTagOf.Tag` of `TagLite`).
                        Some(TypeRef::Class(k))
                            if self.is_opaque_path_class(k) && self.syms.class(c).kind == ClassKind::Object && self.syms.class(k).owner != Owner::Class(c) =>
                        {
                            let d = self.derived_opaque(k, c);
                            self.class_ref(d)
                        }
                        // A class nested in a class through the path written (an object nested in
                        // a class, `Outer.this.Existential.Bounded`), or the class's `this`.
                        Some(TypeRef::Class(k)) if self.is_inner_class(k) => {
                            let path = match other {
                                TType::This(_) => None,
                                _ => self.prefix_type(cx, other).filter(|&p| self.types.is_path(p)),
                            };
                            let prefix = path.unwrap_or_else(|| self.this_prefix(c));
                            self.inner_class_through(k, prefix).unwrap_or_else(|| self.class_ref(k))
                        }
                        Some(r) => self.type_ref_to_type(r, crate::source::Span::default(), false),
                        None if matches!(other, TType::Applied(..)) && self.projected_type_argument(cx, other, name).is_some() => {
                            self.projected_type_argument(cx, other, name).unwrap()
                        }
                        None => {
                            let prefix = self.this_prefix(c);
                            // `this.T` in a trait whose self type is an object (`this: JsonDecoder.type
                            // =>`) is that object's member, and in one whose self type names traits
                            // (`_: FocusBase & KeywordParserBase =>`) a member of those.
                            match self.member_type(prefix, name) {
                                Some(found) => found,
                                None => {
                                    let through_self = self.self_type_classes(c).into_iter().find_map(|k| self.member_type_of(k, name));
                                    match through_self {
                                        Some(r) => self.type_ref_to_type(r, crate::source::Span::default(), false),
                                        None => self.blocked(cx, Shape::TypeMember, t),
                                    }
                                }
                            }
                        }
                    };
                    self.seen_from_inner_object_path(cx, other, c, found)
                }
                Some(Scope::Pkg(p)) => self.type_in_pkg(cx, p, name, t),
                None => {
                    // `C[A]#Inner` names the class nested in `C`, with `C`'s arguments; a nested
                    // class of parameters of its own is its constructor, as a class of a package
                    // is (`Outer#Inner[t]`).
                    if let Some(nested) = self.projected_class(cx, other, name) {
                        if self.is_inner_class(nested) {
                            let prefix = self.map_type(cx, other);
                            if let Some(ty) = self.inner_class_through(nested, prefix) {
                                return ty;
                            }
                        }
                        return self.class_ref(nested);
                    }
                    // `C[?]#T` for a type parameter `T` of `C`: the argument at its position, a
                    // wildcard read as its upper bound (`EndpointInput[?]#T`, which scalac
                    // infers for a call on a wildcard-typed receiver).
                    if let Some(arg) = self.projected_type_argument(cx, other, name) {
                        return arg;
                    }
                    let shape = match other {
                        TType::TermRef(..) | TType::LocalTerm(..) => Shape::PathDependent,
                        TType::This(_) => Shape::TypeMember,
                        _ => Shape::Projection,
                    };
                    let found = match self.prefix_type(cx, other) {
                        Some(p) => self
                            .member_type(p, name)
                            .or_else(|| self.nested_class_on_path(p, name))
                            .or_else(|| self.object_type_on_path(p, name))
                            .or_else(|| self.class_param_argument(p, name)),
                        None => None,
                    };
                    match found {
                        Some(ty) => ty,
                        None => self.blocked(cx, shape, t),
                    }
                }
            },
        }
    }

    /// `C[A, ?]#T` where `T` is a type parameter of `C`: the argument at its position, `A` for
    /// the first, the wildcard itself for the second, so that it agrees with the argument a
    /// receiver of type `C[?]` gives the member's `T`.
    fn projected_type_argument(&mut self, cx: &mut MapCx, prefix: &TType, name: Name) -> Option<TypeId> {
        if !matches!(prefix, TType::Applied(..)) {
            return None;
        }
        let mapped = self.map_type(cx, prefix);
        let Type::Class(c, targs) = self.types.get(self.types.strip_nested(mapped)) else { return None };
        self.complete_class_tparams(c);
        let index = self.syms.class(c).tparams.iter().position(|&tp| self.syms.tparam(tp).name == name)?;
        self.types.items(targs).get(index).copied()
    }

    /// `x.A` for a path whose class has the type parameter `A`: scalac's capture of the
    /// argument, the argument itself (`refs0.A` for `refs0: Iterator[? <: T]`).
    fn class_param_argument(&mut self, prefix: TypeId, name: Name) -> Option<TypeId> {
        let under = self.dealias(prefix);
        let Type::Class(c, targs) = self.types.get(self.types.strip_nested(under)) else { return None };
        self.complete_class_tparams(c);
        let index = self.syms.class(c).tparams.iter().position(|&tp| self.syms.tparam(tp).name == name)?;
        self.types.items(targs).get(index).copied()
    }

    fn type_in_pkg(&mut self, cx: &mut MapCx, pkg: PkgId, name: Name, t: &TType) -> TypeId {
        if pkg == self.b.scala_pkg && self.interner.get(name) == "AnyKind" {
            return self.blocked(cx, Shape::AnyKind, t);
        }
        if let Some(special) = self.special_scala_type(pkg, name) {
            return special;
        }
        // `Predef.String` and the other aliases of `scala.Predef` when no jar defines the
        // object: the types they stand for, which the std has at the level of package `scala`.
        if self.is_predef_pkg(pkg) {
            if self.interner.get(name) == "String" {
                return self.b.t_string;
            }
            // `Predef.Class`, scala-library's alias of `java.lang.Class`.
            if self.interner.get(name) == "Class" {
                if let Some(r) = self.java_lang_pkg().and_then(|lang| self.pkg_type_with_java(lang, name, false)) {
                    return self.type_ref_to_type(r, crate::source::Span::default(), false);
                }
            }
            if let Some(special) = self.special_scala_type(self.b.scala_pkg, name) {
                return special;
            }
            if let Some(r) = self.pkg_type_with_java(self.b.scala_pkg, name, false) {
                return self.type_ref_to_type(r, crate::source::Span::default(), false);
            }
        }
        match self.pkg_type_with_java(pkg, name, false) {
            Some(r) => {
                // A library class the std stands for under another name: the name the pickle
                // gave, which the member's signature keeps (`declared_names`).
                if let (Some(_), TypeRef::Class(c)) = (&self.sig_bound_names, &r) {
                    let c = *c;
                    let info = self.syms.class(c);
                    // Bound under another name, or the class another name binds to, which the
                    // writer's inverse would name otherwise (`immutable.SortedSet`, the binding of
                    // `collection.SortedSet`).
                    let renamed = info.owner != Owner::Package(pkg) || info.name != name;
                    if renamed || self.is_std_binding_target(pkg, name) {
                        self.sig_bound_names.as_mut().unwrap().push((c, pkg, name));
                    }
                }
                self.type_ref_to_type(r, crate::source::Span::default(), false)
            }
            // A static member class of a Java class, which the pickle reaches through the class's companion (entered
            // here as a package, `placeholder_static_nested`): the member class its class entered, where it is.
            None => match self.entered_java_static_member(pkg, name) {
                Some(c) => self.class_ref(c),
                None => match self.placeholder_class(pkg, name, cx.applied_to.unwrap_or(0)) {
                    Some(c) => self.class_ref(c),
                    None => self.blocked(cx, Shape::Unknown, t),
                },
            },
        }
    }

    /// A type member `name` of the class `c`: a nested class, an alias or an opaque type, of
    /// `c` or of its ancestors, entered when the class was.
    /// The classes a trait's declared self type names, an intersection flattened.
    pub(in crate::typer) fn self_type_classes(&mut self, c: ClassId) -> Vec<ClassId> {
        let mut out = Vec::new();
        let Some(declared) = self.syms.class(c).declared_self else { return out };
        let mut stack = vec![declared];
        while let Some(t) = stack.pop() {
            match self.types.get(t) {
                Type::Class(k, _) => out.push(k),
                Type::Nested(_, class) => out.extend(self.types.named_class(class)),
                Type::Inter(a, b) => {
                    stack.push(b);
                    stack.push(a);
                }
                _ => {}
            }
        }
        out
    }

    /// `PolyFunction { def apply[T](a: A, b: B): C }` as `[T] => (A, B) => C`: the one member's
    /// polymorphic method type, its type parameters bound while its parameters and result map.
    fn map_poly_function(&mut self, cx: &mut MapCx, members: &[(u32, Option<TType>)]) -> Option<TypeId> {
        let tasty = self.tasty(cx.file);
        let [(name, Some(info))] = members else { return None };
        if tasty.simple(*name) != Some("apply") {
            return None;
        }
        let TType::Lambda { kind: LambdaKind::Poly, binder, params, result } = info else { return None };
        let ids = self.map_lambda_tparams(cx, *binder, params);
        cx.binders.push((*binder, ids.clone()));
        let fun = match &**result {
            TType::Lambda { kind: LambdaKind::Method, binder: m, params: term_params, result: ret } => {
                let mark = cx.term_binders.len();
                let clause = self.map_clause(cx, *m, term_params);
                let r = self.map_type(cx, ret);
                cx.term_binders.truncate(mark);
                Some(self.poly_apply_fun(cx, clause, r))
            }
            _ => None,
        };
        cx.binders.pop();
        let fun = fun?;
        let ps: Vec<TypeId> = ids.iter().map(|&p| self.types.param(p)).collect();
        Some(self.poly_type(&ps, fun))
    }

    /// The function type of a polymorphic function's `apply` of the clause `clause` and the
    /// result `r`, read whole: a function type with named parameters, the names the pickle
    /// holds (scalac's `x$1` too, which a call may name), as `TreeUnpickler.readMethodic` keeps
    /// what it reads and teq types `[A] => A => A` from the source (`makePolyFunctionType`).
    fn poly_apply_fun(&mut self, cx: &MapCx, clause: ClauseSig, r: TypeId) -> TypeId {
        let file = self.loaded_file(cx).file_id;
        self.named_fun_type_in(file, clause.is_using, clause.params, r, crate::source::Span::default())
    }

    /// The alias or the class a type's head names (`Values` of `Values`, `js.Array` of
    /// `js.Array[Int]`), by its address in the same pickle or through a package or the members
    /// of a class or an object; none for any other type.
    fn named_type_ref(&mut self, cx: &mut MapCx, t: &TType) -> Option<TypeRef> {
        let head = match t {
            TType::Applied(h, _) => &**h,
            _ => t,
        };
        // A type definition of the same pickle, named by its address.
        if let TType::LocalType(addr, _) = head {
            let tables = self.loaded_tables(cx);
            return tables.aliases.get(addr).map(|&a| TypeRef::Alias(a)).or_else(|| tables.classes.get(addr).map(|&c| TypeRef::Class(c)));
        }
        let TType::TypeRef(prefix, n) = head else { return None };
        let tasty = self.tasty(cx.file);
        let name = self.intern_name(&tasty, *n);
        let package = match &**prefix {
            TType::Package(p) => Some(*p),
            TType::This(inner) => match &**inner {
                TType::Package(p) => Some(*p),
                _ => None,
            },
            _ => None,
        };
        let found = match package {
            Some(p) => {
                let pkg = self.resolve_package(cx, p);
                self.pkg_type(pkg, name)
            }
            None => match self.scope_of(cx, prefix) {
                Some(Scope::Class(c)) => self.member_type_of(c, name),
                Some(Scope::Pkg(p)) => self.pkg_type(p, name),
                None => None,
            },
        };
        found
    }

    /// Whether a type names a JavaScript type the std holds as an alias of a Scala type
    /// (`js.Array[Int]`), or an alias or an opaque type of one (`type Values = js.Array[Int]`),
    /// as `Worker::alias_names_js` and `Worker::opaque_names_js` tell.
    pub(super) fn names_js_type(&mut self, cx: &mut MapCx, t: &TType) -> bool {
        match self.named_type_ref(cx, t) {
            Some(TypeRef::Alias(a)) => self.alias_names_js(a),
            Some(TypeRef::Class(c)) => self.opaque_names_js(c),
            _ => false,
        }
    }

    /// A type member `name` of the class `c` or its ancestors: a nested class or an alias. An
    /// object nested under the same name is no type (`object Expr` beside `type Expr[A]`).
    /// The type alias a pickled type names at its head, applied or annotated (`Count` with `type
    /// Count = Long`), where it maps to the class `class_name`: dotty's `typeSymbol` of it is the
    /// alias (`SymInfo::declared_alias`). A name that is the class's own names the class.
    pub(super) fn pickled_alias(&mut self, cx: &mut MapCx, t: &TType, class_name: Name) -> Option<AliasId> {
        match t {
            TType::Annotated(inner, _) | TType::Applied(inner, _) => self.pickled_alias(cx, inner, class_name),
            TType::LocalType(addr, _) => self.loaded_tables(cx).aliases.get(addr).copied(),
            TType::TypeRef(prefix, n) => {
                let tasty = self.tasty(cx.file);
                let name = self.intern_name(&tasty, *n);
                if name == class_name {
                    return None;
                }
                let found = match self.scope_of(cx, prefix) {
                    Some(Scope::Pkg(p)) => self.pkg_type(p, name),
                    Some(Scope::Class(c)) => self.member_type_of(c, name),
                    None => None,
                };
                match found {
                    Some(TypeRef::Alias(a)) => Some(a),
                    _ => None,
                }
            }
            _ => None,
        }
    }

    pub(in crate::typer) fn member_type_of(&mut self, c: ClassId, name: Name) -> Option<TypeRef> {
        if self.syms.class(c).state() == Completion::NotStarted {
            self.complete_class(c);
        }
        let mut owners = vec![c];
        owners.extend(self.syms.class(c).base_types.iter().skip(1).map(|&(b, _)| b));
        for k in owners {
            if let Some(&n) = self.syms.class(k).nested.get(&name) {
                if !self.is_object_class(n) {
                    return Some(TypeRef::Class(n));
                }
            }
            if let Some(&a) = self.syms.class(k).type_aliases.get(&name) {
                return Some(TypeRef::Alias(a));
            }
        }
        None
    }

    fn is_object_class(&self, c: ClassId) -> bool {
        self.syms.class(c).kind == ClassKind::Object || self.syms.class(c).inner_object.is_some()
    }

    fn intern_name(&mut self, tasty: &TastyFile, n: u32) -> Name {
        self.tasty_name(tasty, n)
    }

    /// The types of package `scala` that teq defines itself, and the Java classes it stands
    /// in for.
    fn special_scala_type(&mut self, pkg: PkgId, name: Name) -> Option<TypeId> {
        if pkg == self.b.scala_pkg {
            let text = self.interner.get(name);
            return match text {
                "Any" | "Matchable" => Some(ANY),
                // A bound `A <: Singleton` stays one (kittens' `singleton[A <: Singleton]`).
                "Singleton" => {
                    self.demand_std(pkg, name, crate::stdindex::TYPE);
                    self.note_singleton_class();
                    Some(if self.b.t_singleton == ERROR { ANY } else { self.b.t_singleton })
                }
                "AnyRef" => Some(self.b.t_any_ref),
                "AnyVal" => Some(self.b.t_any_val),
                "Nothing" => Some(NOTHING),
                _ => {
                    if let Some((context, arity)) = function_class(text) {
                        let c = if context { self.context_function_class(arity) } else { self.function_class(arity) };
                        return Some(self.ctor_of(c));
                    }
                    if let Some(digits) = text.strip_prefix("Tuple") {
                        if let Ok(n) = digits.parse::<usize>() {
                            if n > 0 && n <= 22 {
                                let c = self.tuple_class(n);
                                return Some(self.ctor_of(c));
                            }
                        }
                    }
                    None
                }
            };
        }
        if self.is_java_lang(pkg) {
            let text = self.interner.get(name);
            return match text {
                // What a Scala source wrote as `AnyRef`; a Java signature's `Object` would be
                // `Any`, as scalac reads it, once a class file reader supplies one.
                "Object" => Some(self.b.t_any_ref),
                "String" => Some(self.b.t_string),
                _ => None,
            };
        }
        None
    }

    /// A class nested in the object a path leads to: `q.reflect.Symbol` for `q: Quotes`, whose
    /// `reflect` the std defines as an object.
    /// The class of an object a path selects, which a type of that name stands for where the
    /// std has an object for scalac's trait and given (`q.reflect.TypeReprMethods`).
    fn object_type_on_path(&mut self, prefix: TypeId, name: Name) -> Option<TypeId> {
        let under = self.widen_path(prefix);
        let (s, _) = self.find_member(under, name)?;
        match self.syms.sym(s).kind {
            SymKind::Object(c) => Some(self.types.class(c, &[])),
            _ => None,
        }
    }

    fn nested_class_on_path(&mut self, prefix: TypeId, name: Name) -> Option<TypeId> {
        let nested = self.nested_class_through(prefix, name)?;
        if self.is_inner_class(nested) {
            if let Some(ty) = self.inner_class_through(nested, prefix) {
                return Some(ty);
            }
        }
        Some(self.class_ref(nested))
    }

    fn is_predef_pkg(&self, pkg: PkgId) -> bool {
        let info = self.syms.pkg(pkg);
        self.interner.get(info.name) == "Predef" && info.parent == Some(self.b.scala_pkg)
    }

    fn is_java_lang(&self, pkg: PkgId) -> bool {
        let info = self.syms.pkg(pkg);
        self.interner.get(info.name) == "lang"
            && info.parent.map_or(false, |p| self.interner.get(self.syms.pkg(p).name) == "java" && self.syms.pkg(p).parent == Some(ROOT_PKG))
    }

    /// A class that no TASTy file defines, so one written in Java (of the JDK, or of a jar's
    /// own Java sources such as `scala.math.ScalaNumber`): a trait without members until it is
    /// completed, which reads its class file.
    pub(super) fn placeholder_class(&mut self, pkg: PkgId, name: Name, arity: usize) -> Option<ClassId> {
        let file = self.loaded.as_ref().unwrap().java.jdk_file;
        let c = self.syms.new_class(name, ClassKind::Trait, 0, Owner::Package(pkg), file, None, crate::source::Span::default());
        let tparams: Vec<TParamId> = (0..arity)
            .map(|i| {
                let n = self.interner.intern(&format!("T{}", i + 1));
                self.syms.new_tparam(n, 0)
            })
            .collect();
        let targs: Vec<TypeId> = tparams.iter().map(|&p| self.types.param(p)).collect();
        let self_ty = self.types.class(c, &targs);
        let mut info = self.syms.class_mut(c);
        info.tparams = tparams;
        info.base_types.push((c, self_ty));
        self.syms.enter_scoped(self.interner, pkg, name).class = Some(c);
        self.note_runtime_class(pkg, name, c);
        self.loaded_mut().java.add_placeholder(c, pkg, name);
        Some(c)
    }

    pub(super) fn resolve_package(&mut self, cx: &MapCx, n: u32) -> PkgId {
        if let Some(&p) = self.loaded_tables(cx).packages.get(&n) {
            return p;
        }
        let tasty = self.tasty(cx.file);
        let mut segments = Vec::new();
        tasty.segments(n, &mut segments);
        let mut p = ROOT_PKG;
        for seg in segments {
            let text = tasty.name(seg);
            if text == "<empty>" || text == "_root_" {
                continue;
            }
            let name = self.interner.intern(&text);
            // A package of the std's locked Scala.js layer (`org.portablescala.reflect`) opens
            // the layer as a program's path through it would; created bare instead, it would
            // hide the layer's definitions from every later lookup.
            p = match self.demand_std_package(p, name) {
                Some(sub) => sub,
                None => self.syms.sub_pkg(self.interner, p, name),
            };
        }
        self.loaded_tables_mut(cx).packages.insert(n, p);
        p
    }

    /// The object `name` in the scope the prefix names.
    pub(super) fn object_in(&mut self, cx: &mut MapCx, prefix: &TType, name: Name) -> Option<ClassId> {
        let sym = match self.scope_of(cx, prefix)? {
            Scope::Pkg(p) => self.pkg_term(p, name)?.sym()?,
            Scope::Class(c) => {
                self.complete_class(c);
                match self.module_term(c, name) {
                    Some(r) => r.sym()?,
                    // An object a base trait nests (`Promise.this.Strategy` of `PromiseModule`'s),
                    // or a member of the object a trait's self type names (`this: JsonDecoder.type =>`).
                    None => match self.inherited_module_term(c, name) {
                        Some(s) => s,
                        None => {
                            let k = self.self_type_object(c)?;
                            self.complete_class(k);
                            self.module_term(k, name)?.sym()?
                        }
                    },
                }
            }
        };
        match self.syms.sym(sym).kind {
            SymKind::Object(c) => Some(c),
            // A val that stands for an object (`val JsonError = zio.json.JsonError`): the object.
            SymKind::Val => {
                let ret = self.sig_of(sym).ret;
                match self.types.get(ret) {
                    Type::Class(o, _) if self.syms.class(o).kind == ClassKind::Object || self.syms.class(o).inner_object.is_some() => Some(o),
                    _ => None,
                }
            }
            _ => None,
        }
    }

    /// A member of an object nested in a class, reached through a path to it
    /// (`TransformerMacros.this.ExistentialType.UpperBounded[..]`), names the enclosing class's
    /// `this` as the path's prefix (`Existentials.this.Type` there is `TransformerMacros.this.Type`).
    fn seen_from_inner_object_path(&mut self, cx: &mut MapCx, path: &TType, c: ClassId, t: TypeId) -> TypeId {
        let TType::TermRef(outer, _) = path else { return t };
        if !self.types.has_paths(t) || self.syms.class(c).inner_object.is_none() {
            return t;
        }
        let Owner::Class(k) = self.syms.class(c).owner else { return t };
        // The object's own `this` is the path to it, and its enclosing class's what the path
        // selects it on (`AsSeenFromMap.toPrefix` through the object's `TermRef`).
        if let Some(object) = self.prefix_type(cx, path).filter(|&p| self.types.is_path(p)) {
            return self.as_seen_from(t, object, c);
        }
        match self.prefix_type(cx, outer) {
            Some(p) => self.as_seen_from(t, p, k),
            None => t,
        }
    }

    fn inherited_module_term(&mut self, c: ClassId, name: Name) -> Option<SymId> {
        let bases: Vec<ClassId> = self.syms.class(c).base_types.iter().map(|&(b, _)| b).filter(|&b| b != c).collect();
        bases.into_iter().find_map(|b| {
            self.complete_class(b);
            self.module_term(b, name)?.sym()
        })
    }

    /// The object a class's declared self type names, if any.
    fn self_type_object(&mut self, c: ClassId) -> Option<ClassId> {
        let declared = self.syms.class(c).declared_self?;
        match self.types.get(declared) {
            Type::Class(k, _) if self.syms.class(k).kind == ClassKind::Object => Some(k),
            _ => None,
        }
    }

    /// The package or object a static path names.
    pub(super) fn scope_of(&mut self, cx: &mut MapCx, t: &TType) -> Option<Scope> {
        let tasty = self.tasty(cx.file);
        match t {
            TType::Package(p) => Some(Scope::Pkg(self.resolve_package(cx, *p))),
            TType::This(inner) => match &**inner {
                TType::Package(p) => Some(Scope::Pkg(self.resolve_package(cx, *p))),
                TType::LocalType(addr, _) => {
                    let c = self.loaded_tables(cx).classes.get(addr).copied()?;
                    Some(Scope::Class(c))
                }
                TType::TypeRef(prefix, n) if !tasty.is_object_class(*n) => {
                    let name = self.intern_name(&tasty, *n);
                    let r = match self.scope_of(cx, prefix)? {
                        Scope::Pkg(p) => self.pkg_type(p, name)?,
                        Scope::Class(c) => self.member_type_of(c, name)?,
                    };
                    match r {
                        TypeRef::Class(c) => Some(Scope::Class(c)),
                        _ => None,
                    }
                }
                other => self.scope_of(cx, other),
            },
            TType::TermRef(prefix, n) => {
                let name = self.intern_name(&tasty, *n);
                // A package selected from its parent is a term reference too. `Predef.Map` of a
                // body where no jar defines `Predef` is the std's object of package `scala`.
                if let Some(Scope::Pkg(p)) = self.scope_of(cx, prefix) {
                    let p = if self.is_predef_pkg(p) && self.pkg_term(self.b.scala_pkg, name).is_some() { self.b.scala_pkg } else { p };
                    // The statics of a Java class are its companion's, which reading it makes.
                    if let Some(TermRef::Class(c)) = self.pkg_term(p, name) {
                        if self.is_java_placeholder(c) {
                            self.complete_class(c);
                        }
                    }
                    match self.pkg_term(p, name) {
                        Some(TermRef::Package(sub)) => return Some(Scope::Pkg(sub)),
                        Some(r) => {
                            let s = r.sym()?;
                            return match self.syms.sym(s).kind {
                                SymKind::Object(c) => Some(Scope::Class(c)),
                                _ => None,
                            };
                        }
                        None => return Some(Scope::Pkg(self.syms.sub_pkg(self.interner, p, name))),
                    }
                }
                let c = self.object_in(cx, prefix, name)?;
                Some(Scope::Class(c))
            }
            TType::TypeRef(prefix, n) if tasty.is_object_class(*n) => {
                let name = self.intern_name(&tasty, tasty.source_name(*n));
                let c = self.object_in(cx, prefix, name)?;
                Some(Scope::Class(c))
            }
            TType::LocalTerm(addr, _) => {
                let sym = self.loaded_tables(cx).terms.get(addr).copied()?;
                match self.syms.sym(sym).kind {
                    SymKind::Object(c) => Some(Scope::Class(c)),
                    _ => None,
                }
            }
            TType::LocalType(addr, _) => {
                let c = self.loaded_tables(cx).classes.get(addr).copied()?;
                (self.syms.class(c).kind == ClassKind::Object).then_some(Scope::Class(c))
            }
            _ => None,
        }
    }

    fn var_singleton(&mut self, cx: &mut MapCx, t: &TType) -> bool {
        if !matches!(t, TType::TermRef(..) | TType::LocalTerm(..)) {
            return false;
        }
        match self.path_term(cx, t) {
            Some(s) => self.syms.sym(s).kind == SymKind::Var,
            None => false,
        }
    }

    fn projected_class(&mut self, cx: &mut MapCx, prefix: &TType, name: Name) -> Option<ClassId> {
        if !matches!(prefix, TType::Applied(..) | TType::TypeRef(..)) {
            return None;
        }
        let ctor = self.map_type_ctor(cx, prefix);
        let outer = match self.types.get(ctor) {
            Type::Ctor(k) => k,
            Type::Lambda(_, body) => self.types.named_class(body)?,
            _ => self.types.named_class(ctor).filter(|_| !matches!(self.types.get(ctor), Type::This(_)))?,
        };
        self.complete_class(outer);
        self.syms.class(outer).nested.get(&name).copied()
    }

    /// The symbol a path names: a val, a parameter or an object's val.
    /// `p.package.x`, a term of the package object of `p`, is the std's `p.x` where the std
    /// defines one (`scala.package.Either` is the std's `Either` object).
    fn std_package_object_term(&mut self, cx: &mut MapCx, prefix: &TType, name: Name) -> Option<TermRef> {
        let tasty = self.tasty(cx.file);
        let TType::TermRef(pkg, obj) = prefix else { return None };
        let TType::Package(p) = &**pkg else { return None };
        if !is_package_object_name(tasty.simple(tasty.source_name(*obj))) {
            return None;
        }
        let pkg_id = self.resolve_package(cx, *p);
        let r = self.pkg_term(pkg_id, name)?;
        let std_defined = match r {
            TermRef::Class(c) => !self.in_jar(self.syms.class(c).file),
            other => other.sym().map_or(false, |s| !self.in_jar(self.syms.sym(s).file)),
        };
        std_defined.then_some(r)
    }

    pub(super) fn path_term(&mut self, cx: &mut MapCx, t: &TType) -> Option<SymId> {
        let tasty = self.tasty(cx.file);
        match t {
            TType::LocalTerm(addr, _) => self.loaded_tables(cx).terms.get(addr).copied(),
            TType::TermRef(prefix, n) => {
                let name = self.intern_name(&tasty, *n);
                if let Some(r) = self.std_package_object_term(cx, prefix, name) {
                    return r.sym();
                }
                let r = match self.scope_of(cx, prefix)? {
                    Scope::Pkg(p) => self.pkg_term(p, name)?,
                    Scope::Class(c) => {
                        self.complete_class(c);
                        self.module_term(c, name)?
                    }
                };
                r.sym()
            }
            _ => None,
        }
    }

    /// The singleton type of a path: an object's class, `x.type` for a val or a parameter,
    /// `p.x.type` for a val selected from a path that is no object.
    /// A value parameter of a class named by its address in the type of another member
    /// (`(val q: Quotes)(val t: q.reflect.TypeRepr)`): the parameter's accessor on `this`.
    fn class_param_path(&mut self, cx: &mut MapCx, addr: Addr) -> Option<TypeId> {
        let tasty = self.tasty(cx.file);
        let decoder = Decoder::new(&tasty);
        if decoder.tag_at(addr) != crate::tasty::tags::PARAM {
            return None;
        }
        let name = self.intern_name(&tasty, decoder.name_at(addr)?);
        let owner = self
            .loaded_tables(cx)
            .classes
            .iter()
            .filter(|&(&start, _)| start < addr && decoder.tree_end(start) > addr)
            .max_by_key(|&(&start, _)| start)
            .map(|(_, &c)| c)?;
        self.complete_class(owner);
        let this = self.self_type_of(owner);
        let (sym, _) = self.find_member(this, name)?;
        if self.syms.class(owner).kind == ClassKind::Object {
            return Some(self.object_member_path(owner, sym));
        }
        let this = self.types.mk(Type::This(owner));
        Some(self.types.mk(Type::Select(this, sym)))
    }

    fn path_singleton(&mut self, cx: &mut MapCx, t: &TType) -> Option<TypeId> {
        if let TType::ParamRef(..) = t {
            let path = self.map_type(cx, t);
            return self.types.is_path(path).then_some(path);
        }
        if let TType::LocalTerm(addr, None) = t {
            let param = cx.term_binders.iter().rev().flat_map(|(_, ps)| ps.iter()).find(|&&(a, _)| a == *addr && a != 0);
            if let Some(&(_, s)) = param {
                return Some(self.types.mk(Type::Term(s)));
            }
        }
        let tasty = self.tasty(cx.file);
        // A val of the recursive type being mapped, through its self: `RecThis.a`, the path the
        // source makes inside the refinement (a `TERMREF` over `RECthis` or over the refinement
        // tree's own `this`, a definition of the tree by its address).
        let through_self = match t {
            TType::TermRef(prefix, n) => rec_self(prefix).map(|a| (a, self.intern_name(&tasty, *n))),
            TType::LocalTerm(addr, Some(prefix)) => match (rec_self(prefix), Decoder::new(&tasty).name_at(*addr)) {
                (Some(a), Some(n)) => Some((a, self.intern_name(&tasty, n))),
                _ => None,
            },
            _ => None,
        };
        if let Some((addr, name)) = through_self {
            let this = cx.rec_this(addr)?;
            let this = self.types.mk(this);
            // A name the refinements do not declare is the parent's member, selected on the
            // self as the source selects it (`P { type T = a.b.T }`'s `a`).
            let inherited = match cx.rec_parents.iter().rev().find(|(a, ..)| *a == addr) {
                Some((_, parent, own)) if !own.contains(&name) => Some(parent.clone()),
                _ => None,
            };
            if let Some(parent) = inherited {
                let parent = self.map_type(cx, &parent);
                if let Some((sym, _)) = self.find_member(parent, name) {
                    return Some(self.types.mk(Type::Select(this, sym)));
                }
            }
            let file_id = self.loaded_file(cx).file_id;
            let sym = self.rec_val(cx, addr, name, file_id);
            return Some(self.types.mk(Type::Select(this, sym)));
        }
        let (receiver, sym) = match t {
            // A local selected through a path (`this.subtype.typeInfo`, as an export forwarder
            // is typed) keeps the path as its prefix.
            TType::LocalTerm(addr, path) => {
                let Some(sym) = self.loaded_tables(cx).terms.get(addr).copied() else {
                    return self.class_param_path(cx, *addr);
                };
                let prefix = match path.as_deref() {
                    Some(this @ TType::This(_)) => match self.scope_of(cx, this) {
                        Some(Scope::Class(c)) if self.syms.class(c).kind != ClassKind::Object => Some(self.types.mk(Type::This(c))),
                        Some(Scope::Class(c)) => Some(self.types.class(c, &[])),
                        _ => None,
                    },
                    Some(p @ (TType::LocalTerm(..) | TType::TermRef(..))) => self.path_singleton(cx, p),
                    _ => None,
                };
                (prefix, sym)
            }
            // A member of a path down from the recursive type's self: the path, then the member
            // its type gives (`RecThis.a.b`).
            TType::TermRef(prefix, n) if through_rec_self(prefix) => {
                let name = self.intern_name(&tasty, *n);
                let p = self.path_singleton(cx, prefix)?;
                let under = self.widen_path(p);
                let (s, _) = self.find_member(under, name)?;
                (Some(p), s)
            }
            TType::TermRef(prefix, n) => {
                let name = self.intern_name(&tasty, *n);
                if let Some(r) = self.std_package_object_term(cx, prefix, name) {
                    match r {
                        TermRef::Class(c) => return Some(self.class_ref(c)),
                        r => (None, r.sym()?)
                    }
                } else {
                match self.scope_of(cx, prefix) {
                    Some(Scope::Pkg(p)) => match self.pkg_term(p, name)? {
                        TermRef::Class(c) => return Some(self.class_ref(c)),
                        r => (None, r.sym()?),
                    },
                    Some(Scope::Class(c)) => {
                        self.complete_class(c);
                        // An inherited member, and one of a trait's self type (`_: FocusBase
                        // =>`), is selected on `this` too.
                        let s = match self.module_term(c, name) {
                            Some(r) => r.sym()?,
                            None => {
                                let mut classes = vec![c];
                                classes.extend(self.self_type_classes(c));
                                let mut found = None;
                                for k in classes {
                                    let kt = self.self_type_of(k);
                                    if let Some((s, _)) = self.find_member(kt, name) {
                                        found = Some(s);
                                        break;
                                    }
                                }
                                found?
                            }
                        };
                        let prefix = if self.syms.class(c).kind == ClassKind::Object { self.types.class(c, &[]) } else { self.types.mk(Type::This(c)) };
                        (Some(prefix), s)
                    }
                    // A member of a structural type (`x.asInstanceOf[{ def ctx: C }].ctx`):
                    // no path, the member's type.
                    None if matches!(&**prefix, TType::Refined(..)) => {
                        let refined = self.map_type(cx, prefix);
                        let member = self.refined_term(refined, name)?;
                        return Some(self.refinement_sig(member).ret);
                    }
                    None => {
                        let p = match &**prefix {
                            TType::TermRef(..) | TType::LocalTerm(..) => self.path_singleton(cx, prefix)?,
                            // A member read through a type prefix (`MsMembers#N.type`, a nested object
                            // of an unstable receiver, which dotty's `widenInferred` keeps), on the
                            // prefix read as a type, as dotty's unpickler makes the term reference:
                            // the typer's own form, `inferred_module_ref`'s `Select(prefix, object)`.
                            _ => {
                                let p = self.map_type(cx, prefix);
                                if !matches!(&**prefix, TType::ParamRef(..)) || !self.types.is_path(p) {
                                    let (s, _) = self.find_member(p, name)?;
                                    return Some(self.types.mk(Type::Select(p, s)));
                                }
                                p
                            }
                        };
                        // A static of a Java class (`TimeUnit.SECONDS`, the type scala-library's
                        // `duration.SECONDS` declares), its statics object's member.
                        let java_static = match self.types.get(p) {
                            Type::Class(jc, _) if self.is_java_class(jc) => {
                                let statics = self.syms.class(jc).companion;
                                statics.and_then(|o| self.module_term(o, name)).and_then(|r| r.sym())
                            }
                            _ => None,
                        };
                        match java_static {
                            Some(s) => (None, s),
                            None => {
                                let under = self.widen_path(p);
                                let (s, _) = self.find_member(under, name)?;
                                (Some(p), s)
                            }
                        }
                    }
                }
                }
            }
            _ => return None,
        };
        // A member of an object is read on it as the typer reads it (`object_member_path`): the
        // member itself where the object declares it, through the object where a trait does.
        let object = receiver.and_then(|p| match self.types.get(p) {
            Type::Class(c, _) if self.syms.class(c).kind == ClassKind::Object => Some(c),
            _ => None,
        });
        let prefix = receiver.filter(|_| object.is_none());
        let info = self.syms.sym(sym);
        match info.kind {
            // An object nested in a class is a path through the instance (`AggregationOps.this.
            // AggregationFramework`), whose members' types name the instance, as the typer makes it.
            SymKind::Object(_) if prefix.is_some_and(|p| matches!(self.types.get(p), Type::This(_))) => Some(self.types.mk(Type::Select(prefix.unwrap(), sym))),
            SymKind::Object(c) => Some(self.types.class(c, &[])),
            // An export forwarder of an object (`final def T: O.type`) is the object's path; a def
            // of no clauses of the std's object standing for a JDK class's statics stands for a
            // static field, which is stable as dotty's `ClassfileParser` reads a final one
            // (`TimeUnit.SECONDS.type` of scala-library's `duration.SECONDS`).
            SymKind::Def => {
                let (owner, stable, file) = (info.owner, info.stable, info.file);
                // An export's forwarder of the program, which a pickle of the module's own products
                // names where part of the module is built again, has its signature from its making
                // (`make_forwarder`): it is read, nothing asked. Any other def is asked for its
                // signature: a library's, and a written def of the program too, which is a path
                // where its result is a singleton (`Types.isStable`: `tp.info.isStable`).
                if !(self.program_file(file) && self.syms.is_forwarder(sym)) {
                    self.sig_of(sym);
                }
                let sig = self.syms.sig(sym);
                let ret = sig.ret;
                let plain = sig.tparams.is_empty() && sig.clauses.is_empty();
                match self.types.get(ret) {
                    Type::Class(c, _) if plain && self.syms.class(c).kind == ClassKind::Object => Some(ret),
                    // A def its pickle marks stable, an export's forwarder of a stable member
                    // (dotty's `StableRealizable`): a path, as a val is.
                    _ if plain && stable => Some(match (object, prefix) {
                        (Some(o), _) => self.object_member_path(o, sym),
                        (None, Some(p)) => self.types.mk(Type::Select(p, sym)),
                        (None, None) => self.types.mk(Type::Term(sym)),
                    }),
                    _ if plain && matches!(owner, Owner::Class(o) if self.syms.class(o).kind == ClassKind::Object && self.std_jvm_class(o).is_some()) => Some(match prefix {
                        Some(p) => self.types.mk(Type::Select(p, sym)),
                        None => self.types.mk(Type::Term(sym)),
                    }),
                    _ if plain && self.types.is_path(ret) => Some(receiver.map_or(ret, |p| self.seen_from_prefix(ret, p, sym))),
                    _ => None,
                }
            }
            SymKind::Var | SymKind::Overloaded(_) => None,
            _ if info.by_name => None,
            // A val standing for an object (`val Either = scala.util.Either` of `scala.package`)
            // has the object's type, as the object does. A val of the program, which a pickle of
            // the module's own products names where part of the module is built again, is its
            // path: its signature is the program's to compute, on whichever worker claimed it,
            // and is not asked for here (dotty's unpickler makes `TermRef(prefix, name)` and
            // forces nothing, `TreeUnpickler.readType`); what the val stands for is asked where
            // a type is compared (`declared_singleton`, `val_of_object`).
            SymKind::Val => {
                let ret = if self.program_file(info.file) { None } else { Some(self.sig_of(sym).ret) };
                match ret.map(|ret| (ret, self.types.get(ret))) {
                    Some((ret, Type::Class(c, _))) if self.syms.class(c).kind == ClassKind::Object => Some(ret),
                    _ => Some(match (object, prefix) {
                        (Some(o), _) => self.object_member_path(o, sym),
                        (None, Some(p)) => self.types.mk(Type::Select(p, sym)),
                        (None, None) => self.types.mk(Type::Term(sym)),
                    }),
                }
            }
            _ => Some(match (object, prefix) {
                (Some(o), _) => self.object_member_path(o, sym),
                (None, Some(p)) => self.types.mk(Type::Select(p, sym)),
                (None, None) => self.types.mk(Type::Term(sym)),
            }),
        }
    }

    /// A wildcard argument read by the variance of the parameter it fills: its upper bound in a
    /// covariant position, its lower one in a contravariant, else a wildcard.
    pub(super) fn wildcard_arg(&mut self, cx: &mut MapCx, variance: i8, lo: &TType, hi: &TType) -> TypeId {
        let open_lo = self.is_open_bound(cx, lo, false);
        let open_hi = self.is_open_bound(cx, hi, true);
        match variance {
            1 => {
                if open_hi {
                    ANY
                } else {
                    self.map_type(cx, hi)
                }
            }
            -1 => {
                if open_lo {
                    NOTHING
                } else {
                    self.map_type(cx, lo)
                }
            }
            // `? >: A <: A`, which scalac writes for an inferred argument, is `A`.
            _ => {
                let l = if open_lo { NOTHING } else { self.map_type(cx, lo) };
                let h = if open_hi { ANY } else { self.map_type(cx, hi) };
                self.types.bounded_wild(l, h)
            }
        }
    }

    /// The variances of a constructor's parameters, an unknown one being invariant.
    pub(super) fn ctor_variances(&mut self, ctor: TypeId) -> Vec<i8> {
        match self.types.get(ctor) {
            Type::Ctor(c) => {
                self.complete_class_tparams(c);
                self.syms.class(c).tparams.iter().map(|&p| self.syms.tparam(p).variance).collect()
            }
            _ => Vec::new(),
        }
    }

    fn map_applied(&mut self, cx: &mut MapCx, tycon: &TType, args: &[TType], t: &TType) -> TypeId {
        let tasty = self.tasty(cx.file);
        if let TType::TypeRef(prefix, n) = tycon {
            if is_scala_pkg(&tasty, prefix) {
                let name = tasty.simple(*n).unwrap_or("");
                if let Some((context, arity)) = function_class(name) {
                    if arity + 1 == args.len() {
                        let ps: Vec<TypeId> = args[..arity].iter().map(|a| self.map_type(cx, a)).collect();
                        let r = self.map_type(cx, &args[arity]);
                        return if context { self.ctx_fun_type(&ps, r) } else { self.fun_type(&ps, r) };
                    }
                }
                if name == "<repeated>" && args.len() == 1 {
                    let elem = self.map_type(cx, &args[0]);
                    return match self.seq_class() {
                        Some(seq) => self.applied_class(seq, &[elem]),
                        None => elem,
                    };
                }
            }
        }
        cx.applied_to = Some(args.len());
        let ctor = self.map_type_ctor(cx, tycon);
        cx.applied_to = None;
        let params: Vec<TParamId> = match self.types.get(ctor) {
            Type::Ctor(c) => {
                self.complete_class_tparams(c);
                self.syms.class(c).tparams.clone()
            }
            Type::Lambda(l, _) => self
                .types
                .items(l)
                .iter()
                .filter_map(|&p| match self.types.get(p) {
                    Type::Param(p) => Some(p),
                    _ => None,
                })
                .collect(),
            _ => Vec::new(),
        };
        let mut resolved = Vec::with_capacity(args.len());
        for (i, a) in args.iter().enumerate() {
            let variance = params.get(i).map_or(0, |&p| self.syms.tparam(p).variance);
            let mapped = match a {
                TType::Bounds(lo, hi) => self.wildcard_arg(cx, variance, lo, hi),
                other => self.map_type_ctor(cx, other),
            };
            resolved.push(mapped);
        }
        if self.types.contains_error(ctor) {
            return ctor;
        }
        if let Type::Ctor(c) = self.types.get(ctor) {
            if self.class_arity(c) != resolved.len() {
                return self.blocked(cx, Shape::Unknown, t);
            }
        }
        let applied = self.applied_ctor(ctor, &resolved);
        if applied == ERROR {
            return self.blocked(cx, Shape::Unknown, t);
        }
        applied
    }
}

/// Whether the term parameters of a method type are a `using` clause: the `apply` scalac gives the
/// refinement of a polymorphic function type over a context function (`[A] => T[A] ?=> R`).
pub(super) fn is_using_clause(params: &[crate::tasty::tree::TParam]) -> bool {
    params.first().map_or(false, |p| p.flags.has(crate::tasty::tags::GIVEN))
}

/// The object scalac keeps a package's top-level definitions in: `package` for a package
/// object, `X$package` for the top-level definitions of the file `X.scala`.
/// The Java classes scala-library's `scala` package object aliases, with their package.
const SCALA_PACKAGE_JAVA_ALIASES: &[(&str, &str)] = &[
    ("Cloneable", "java.lang"),
    ("Serializable", "java.io"),
    ("Throwable", "java.lang"),
    ("Exception", "java.lang"),
    ("Error", "java.lang"),
    ("RuntimeException", "java.lang"),
    ("NullPointerException", "java.lang"),
    ("ClassCastException", "java.lang"),
    ("IndexOutOfBoundsException", "java.lang"),
    ("ArrayIndexOutOfBoundsException", "java.lang"),
    ("StringIndexOutOfBoundsException", "java.lang"),
    ("UnsupportedOperationException", "java.lang"),
    ("IllegalArgumentException", "java.lang"),
    ("NoSuchElementException", "java.util"),
    ("NumberFormatException", "java.lang"),
    ("AbstractMethodError", "java.lang"),
    ("InterruptedException", "java.lang"),
];

pub(super) fn is_package_object_name(stem: Option<&str>) -> bool {
    stem.map_or(false, |s| s == "package" || s.ends_with("$package"))
}
