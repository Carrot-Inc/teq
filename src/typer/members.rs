//! Type members seen through a prefix: `x.T`, `C.this.T`, `C#T`, and the refinements that fix
//! them. A member that the prefix fixes is replaced by what it equals as soon as it is looked
//! up, so a `Type::Member` in the store is always abstract and is compared by its prefix and
//! name, as scalac compares type references.

use super::Worker;
use crate::intern::{FxMap, Name};
use crate::symbols::*;
use crate::types::*;

thread_local! {
    /// How many refinements, on this thread, held by a type parameter's bound alone: the member
    /// a refinement of the bound declares, where no refinement written on the type and no
    /// class's member held (`refinement_holds`). A comparison's caller reads it before and
    /// after to learn that the comparison held that way (`held_through_bound`).
    static HELD_THROUGH_BOUND: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
}

/// The count of refinements that held by a type parameter's bound alone on this thread.
pub(super) fn held_through_bound() -> u64 {
    HELD_THROUGH_BOUND.with(|n| n.get())
}

/// What a type member is through a prefix.
#[derive(Clone, Copy, Debug)]
pub enum MemberInfo {
    Alias(TypeId),
    Bounds(TypeId, TypeId),
}

/// The deepest nesting of bounds through bounds that a lookup follows before it gives up;
/// cyclic bounds are reported where they are declared.
/// The shape of a `Blocked` type standing for a member a path cannot resolve.
pub(super) const UNRESOLVED_MEMBER: &str = "unresolved member";

const MAX_DEPTH: u32 = 32;
const MAX_STEPS: u32 = 4096;

impl<'a> Worker<'a> {
    /// The signature of the member `sym` as class `c` sees it, its own type parameters for its
    /// parameters: a member of a generic base class (`object Strings extends Impl[String]`,
    /// `trait Stack extends Parent[String]`) with the base's type parameters bound as `c`'s base
    /// type binds them, as scalac's `asSeenFrom` gives a trait's super accessor
    /// (`SuperAccessors`' `superInfo`).
    pub fn member_sig_seen_from(&mut self, sym: SymId, c: ClassId) -> MethodSig {
        let sig = self.sig_of(sym).clone();
        let Owner::Class(k) = self.syms.sym(sym).owner else { return sig };
        self.sig_in_subclass(sig, k, c)
    }

    pub(super) fn sig_in_subclass(&mut self, sig: MethodSig, k: ClassId, c: ClassId) -> MethodSig {
        if k == c || self.syms.class(k).tparams.is_empty() {
            return sig;
        }
        let own: Vec<TypeId> = self.syms.class(c).tparams.iter().map(|&p| self.types.param(p)).collect();
        let this = self.types.class(c, &own);
        let Some(base) = self.base_type(this, k) else { return sig };
        let mut subst = self.owner_subst(base);
        // The method's own type parameters get copies whose bounds are seen through the
        // qualifier too (`narrow[B <: A]` of `Impl[String]` is `narrow[B <: String]`); the
        // declaration's stay as they are.
        let mut tparams = sig.tparams.clone();
        let bounded = sig.tparams.iter().any(|&t| {
            let info = self.syms.tparam(t);
            self.types.subst(info.upper, &subst) != info.upper || self.types.subst(info.lower, &subst) != info.lower
        });
        if bounded {
            let fresh: Vec<TParamId> = sig
                .tparams
                .iter()
                .map(|&t| {
                    let info = self.syms.tparam(t).clone();
                    let n = self.syms.new_tparam(info.name, info.variance);
                    self.syms.tparams[n.idx()] = info;
                    n
                })
                .collect();
            for (&old, &new) in sig.tparams.iter().zip(&fresh) {
                subst.push((old, self.types.param(new)));
            }
            for &n in &fresh {
                let (upper, lower) = (self.syms.tparam(n).upper, self.syms.tparam(n).lower);
                let (upper, lower) = (self.types.subst(upper, &subst), self.types.subst(lower, &subst));
                let info = &mut self.syms.tparams[n.idx()];
                info.upper = upper;
                info.lower = lower;
            }
            tparams = fresh;
        }
        let types = &self.types;
        MethodSig {
            tparams,
            clauses: sig
                .clauses
                .iter()
                .map(|cl| ClauseSig { params: cl.params.iter().map(|p| ParamSig { ty: types.subst(p.ty, &subst), ..p.clone() }).collect(), ..cl.clone() })
                .collect(),
            ret: types.subst(sig.ret, &subst),
            declared: crate::tir::NO_TYPE,
        }
    }

    /// The prefix of the type members of `c` inside its body: `C.this`, or the object itself.
    /// Whether the alias `a` is declared private, unqualified, in the program.
    pub fn private_alias(&self, a: AliasId) -> bool {
        let info = &self.syms.aliases[a.idx()];
        // A library's, as its pickle flags it.
        let Some(d) = info.def else { return self.loaded.as_ref().map_or(false, |l| l.private_aliases.contains_key(&a)) };
        if self.in_jar(info.file) || self.is_body_file(info.file) {
            return false;
        }
        let ast = self.ast(info.file);
        let def = ast.def(d);
        def.mods & crate::ast::mods::PRIVATE != 0 && !ast.access_scopes.iter().any(|&(at, _)| at == def.span.start)
    }

    /// Whether the class `c` is declared private, unqualified: a program's by its definition, a
    /// library's as its pickle flags it, a Java member class as its class file does.
    pub fn private_class(&self, c: ClassId) -> bool {
        if self.is_java_class(c) {
            return self.java_private_member_class(c);
        }
        let info = self.syms.class(c);
        if info.mods & crate::ast::mods::PRIVATE == 0 {
            return false;
        }
        match info.def {
            Some(d) if !self.in_jar(info.file) && !self.is_body_file(info.file) => {
                let ast = self.ast(info.file);
                let at = ast.def(d).span.start;
                !ast.access_scopes.iter().any(|&(scope, _)| scope == at)
            }
            _ => true,
        }
    }

    pub fn this_prefix(&mut self, c: ClassId) -> TypeId {
        if self.syms.class(c).kind == ClassKind::Object {
            let t = self.types.class(c, &[]);
            // Under semantic typing an object's own `this` is retained as written, dotty's `ThisType` of the
            // module class, apart from a reference to the object (`object_ref`).
            if self.semantic {
                let this = self.types.mk(Type::This(c));
                return self.types.retained(t, Retention::Written(this));
            }
            t
        } else {
            self.types.mk(Type::This(c))
        }
    }

    /// The object `c` referenced as a value: its class's type, retained under semantic typing as dotty's `TermRef`
    /// of the module.
    pub fn object_ref(&mut self, c: ClassId) -> TypeId {
        let t = self.types.class(c, &[]);
        match self.syms.class(c).module_sym {
            Some(m) if self.semantic => self.types.retained(t, Retention::Object(m)),
            _ => t,
        }
    }

    /// The path of the member `s` read on the object `o`, dotty's `TermRef(o, s)`: a member a
    /// class or trait declares is one value per instance, read through the object (`B.U` and
    /// `C.U` of a trait's object `U` that the objects `B` and `C` extend); an object's own member
    /// is one value wherever it is reached from, the member itself.
    pub fn object_member_path(&mut self, o: ClassId, s: SymId) -> TypeId {
        match self.syms.sym(s).owner {
            Owner::Class(k) if k != o && self.syms.class(k).kind != ClassKind::Object => {
                let object = self.types.class(o, &[]);
                self.types.mk(Type::Select(object, s))
            }
            _ => self.types.mk(Type::Term(s)),
        }
    }

    /// `p.Inner` for a class nested in a class or trait that `p`'s type derives from: the class
    /// through the prefix (`inner_class_through`).
    #[cold]
    fn inner_class_member(&mut self, prefix: TypeId, name: Name) -> Option<TypeId> {
        let under = if self.types.is_path(prefix) { self.path_underlying(prefix) } else { prefix };
        let under = self.dealias(under);
        // Each part of an intersection, a self type's (`this: Derivation =>`) included.
        let mut parts = vec![under];
        let mut classes = Vec::new();
        while let Some(t) = parts.pop() {
            match self.types.get(t) {
                Type::Inter(a, b) => parts.extend([b, a]),
                _ => classes.extend(self.class_of(t)),
            }
        }
        let inner = classes.into_iter().find_map(|c| {
            self.complete_class(c);
            let bases: Vec<ClassId> = self.syms.class(c).base_types.iter().map(|&(b, _)| b).collect();
            bases.into_iter().find_map(|b| self.syms.class(b).nested.get(&name).copied())
        })?;
        if !self.is_inner_class(inner) {
            return None;
        }
        self.inner_class_through(inner, prefix)
    }

    /// Whether `c` is a class or trait nested in a class or trait (an object nested there is
    /// such a class, `ClassInfo::inner_object`): dotty's non-static class, whose type through an
    /// instance of its owner carries that instance as its prefix (`Type::Nested`) and whose bare
    /// `Class` is its type through the owner's `this`. An enum nested in a class keeps one type
    /// (DIFFERENCES); its companion is an object of each enclosing instance, and a case of it a
    /// class of that object, typed through its path (`B.E.Three`, dotty's `TypeRef(B.E, Three)`).
    pub fn is_inner_class(&self, c: ClassId) -> bool {
        let info = self.syms.class(c);
        (matches!(info.kind, ClassKind::Class | ClassKind::Trait | ClassKind::Enum)
            || info.kind == ClassKind::EnumCase && info.singleton.is_none() && matches!(info.owner, Owner::Class(o) if self.syms.class(o).inner_object.is_some()))
            && info.mods & crate::ast::mods::JAVA_STATIC == 0
            && matches!(info.owner, Owner::Class(o) if !matches!(self.syms.class(o).kind, ClassKind::Object | ClassKind::Builtin))
    }

    /// Whether the prefix of an occurrence of `c` is the instance of its enclosing class that it
    /// was made in, as dotty's `toPrefix` walks any class that is not static: an inner class, and
    /// a given's class nested in a class (`po.given_Conversion_I_Int`, whose members name `P.this`).
    #[inline]
    fn has_outer_prefix(&self, c: ClassId) -> bool {
        self.is_inner_class(c) || self.syms.class(c).kind == ClassKind::GivenImpl && self.enclosing_instance_class(c).is_some()
    }

    /// The class nested in a class that `c` inherits under `name`, which `inherited_type_member`
    /// names through `c`'s `this` (`TypeRef::Member`): a parent clause, a constructor pattern,
    /// a completion candidate and a definition's target read it as that class.
    pub fn inherited_inner_class(&self, c: ClassId, name: Name) -> Option<ClassId> {
        let bases = &self.syms.class(c).base_types;
        let k = bases.iter().skip(1).find_map(|&(b, _)| self.syms.class(b).nested.get(&name).copied())?;
        self.is_inner_class(k).then_some(k)
    }

    /// Marks an inner class in the store as naming its owner's `this`, as an opaque type of a
    /// class is (`mark_opaque_in_class`), before any type over it is made: a type reads the
    /// marks once, when it is made, and `rebase` visits the bare class then.
    pub(super) fn mark_inner_class(&self, c: ClassId) {
        if self.is_inner_class(c) {
            self.types.mark_path_class(c);
        }
    }

    /// Whether `c` is an opaque type declared in a class or trait, the store's other kind of
    /// class that names its owner's `this`.
    pub fn is_opaque_path_class(&self, c: ClassId) -> bool {
        self.syms.class(c).kind == ClassKind::Opaque && self.types.is_path_class(c)
    }

    /// `prefix.C[Ts]` for `class`, the `Class` of an inner class with its own arguments: the
    /// bare class where the prefix is its owner's `this`, which is what the bare class stands
    /// for, so that one occurrence has one type. Through the `this` of a class deriving from the
    /// owner it is that class's (`Sub.this.Inner`, whose enclosing arguments `Sub` fixes).
    pub fn nested_type(&mut self, prefix: TypeId, class: TypeId) -> TypeId {
        let Type::Class(c, _) = self.types.get(class) else { return class };
        if let (Type::This(k), Owner::Class(o)) = (self.types.get(prefix), self.syms.class(c).owner) {
            if k == o {
                return class;
            }
        }
        self.types.mk(Type::Nested(prefix, class))
    }

    /// `p.A` for a type parameter `A` of the class of `p`'s type, which only a library body
    /// names: the argument `p`'s type gives it, a wildcard included, as scalac names the
    /// capture of a wildcard (`val v: kv._2.head.A` of a `Slot[?]`).
    #[cold]
    fn class_param_member(&mut self, prefix: TypeId, name: Name) -> Option<TypeId> {
        if !self.types.is_path(prefix) || !self.is_body_file(self.env.file) {
            return None;
        }
        let under = self.path_underlying(prefix);
        let under = self.dealias(under);
        let Type::Class(c, args) = self.types.get(under) else { return None };
        self.complete_class_tparams(c);
        let index = self.syms.class(c).tparams.iter().position(|&tp| self.syms.tparam(tp).name == name)?;
        self.types.items(args).get(index).copied()
    }

    /// An inner class seen through `prefix`, an instance of its owner: `prefix.C` (`nested_type`),
    /// a lambda over the class's own parameters where it has any; the enclosing classes'
    /// arguments are the prefix's (`outer_seen_from`), a jar's class's as a source class's. None
    /// where the prefix is no instance of the enclosing class.
    pub fn inner_class_through(&mut self, c: ClassId, prefix: TypeId) -> Option<TypeId> {
        // A class defined further down the file has its parameters entered first.
        self.complete_class_tparams(c);
        let info = self.syms.class(c);
        let Owner::Class(o) = info.owner else { return None };
        let own: Vec<TParamId> = info.tparams.clone();
        self.base_type(prefix, o)?;
        let own_types: Vec<TypeId> = own.iter().map(|&p| self.types.param(p)).collect();
        let class = self.types.class(c, &own_types);
        let class = self.nested_type(prefix, class);
        if own.is_empty() {
            return Some(class);
        }
        // Through its owner's `this` it is the bare class, whose constructor is the class's own
        // (dotty's unapplied `TypeRef`), not a lambda over it: `new Success[U](..) { .. }` in a
        // jar's body of a member of the enclosing trait.
        if !matches!(self.types.get(class), Type::Nested(..)) {
            return Some(self.ctor_of(c));
        }
        let l = self.types.list(&own_types);
        Some(self.types.mk(Type::Lambda(l, class)))
    }

    /// Whether `k`, or a class `k` derives from, encloses the inner class `b`.
    fn encloses(&self, k: ClassId, b: ClassId) -> bool {
        let mut cls = b;
        for _ in 0..MAX_DEPTH {
            if !self.is_inner_class(cls) {
                return false;
            }
            let Owner::Class(o) = self.syms.class(cls).owner else { return false };
            if o == k || self.syms.class(o).base_types.iter().any(|&(x, _)| x == k) {
                return true;
            }
            cls = o;
        }
        false
    }

    /// `t`, a type of the body of the inner class `c` (its enclosing classes' `this`, type
    /// parameters and inner classes), as seen from the occurrence `prefix.C`: dotty's
    /// `asSeenFrom` of the enclosing classes, their parameters taking the arguments of the
    /// prefix's base types (`outer_subst`) and their `this` the prefix (`AsSeenFromMap.toPrefix`).
    pub fn outer_seen_from(&mut self, t: TypeId, prefix: TypeId, c: ClassId) -> TypeId {
        let Owner::Class(o) = self.syms.class(c).owner else { return t };
        let subst = self.outer_subst(prefix, c);
        let t = self.types.subst(t, &subst);
        if !self.types.has_paths(t) {
            return t;
        }
        self.rebase(t, &Rebase { this_of: Some((o, prefix)), terms: &[], approx: false, own: false, keep: false })
    }

    /// The type parameters of the classes enclosing the inner class `c`, mapped to the arguments
    /// of the base types of the prefix `prefix.C` gives them, walking outward through each
    /// prefix's own (dotty's `toPrefix` through `baseType(cls).normalizedPrefix`).
    pub fn outer_subst(&mut self, prefix: TypeId, c: ClassId) -> Subst {
        let mut subst = Subst::new();
        let (mut cls, mut pre) = (c, prefix);
        for _ in 0..MAX_DEPTH {
            let Owner::Class(o) = self.syms.class(cls).owner else { break };
            if !self.has_outer_prefix(cls) {
                break;
            }
            let Some(base) = self.base_type(pre, o) else { break };
            let (next, class) = match self.types.get(base) {
                Type::Nested(p, class) => (Some(p), class),
                _ => (None, base),
            };
            if let Type::Class(_, args) = self.types.get(class) {
                self.settle_class(o);
                let tparams = self.syms.class(o).tparams.clone();
                subst.extend(tparams.into_iter().zip(self.types.items(args).iter().copied()));
            }
            match next {
                Some(p) => (cls, pre) = (o, p),
                None => break,
            }
        }
        subst
    }

    /// `C.this` of a class `k` enclosing `c`, whose instance `prefix` is, or enclosing a base
    /// class of `c` (the class declaring the member the type is of), dotty's `toPrefix`: the
    /// prefix of the occurrence of that class the prefix's type gives (its `normalizedPrefix`,
    /// the owner's `this` for a bare class), outward until a class deriving from `k`.
    fn enclosing_this(&mut self, k: ClassId, c: ClassId, prefix: TypeId) -> Option<TypeId> {
        if let Some(found) = self.to_prefix(k, c, prefix) {
            return Some(found);
        }
        let bases: Vec<ClassId> = self.syms.class(c).base_types.iter().skip(1).map(|&(b, _)| b).collect();
        let enclosed: Vec<ClassId> = bases.into_iter().filter(|&b| self.encloses(k, b)).collect();
        enclosed.into_iter().find_map(|b| self.to_prefix(k, b, prefix))
    }

    /// The walk of `enclosing_this` from the inner class `cls`.
    fn to_prefix(&mut self, k: ClassId, cls: ClassId, prefix: TypeId) -> Option<TypeId> {
        let (mut cls, mut pre) = (cls, prefix);
        for _ in 0..MAX_DEPTH {
            if !self.has_outer_prefix(cls) {
                return None;
            }
            let Owner::Class(o) = self.syms.class(cls).owner else { return None };
            // A path to an object nested in a class (`PTP.this.Product`) is its own instance:
            // its prefix is what the object is selected on, as dotty's `normalizedPrefix` of
            // the object's `TermRef` is.
            let next = match self.types.get(pre) {
                Type::Select(q, v) if self.syms.class(cls).inner_object == Some(v) => q,
                _ => {
                    let base = self.base_type(pre, cls)?;
                    match self.types.get(base) {
                        Type::Nested(p, _) => p,
                        _ => self.types.mk(Type::This(o)),
                    }
                }
            };
            if o == k || self.syms.class(o).base_types.iter().any(|&(b, _)| b == k) {
                return Some(next);
            }
            (cls, pre) = (o, next);
        }
        None
    }

    /// A type another module's class exports (`car.Fuel` of `class Car: export Engine.*`): its
    /// pickle's forwarder is no type member of the class, the class's export table holds it.
    fn product_exported_type(&mut self, prefix: TypeId, name: Name) -> Option<TypeId> {
        let under = match self.types.get(prefix) {
            Type::Class(..) => prefix,
            _ => self.path_underlying(prefix),
        };
        let Type::Class(c, _) = self.types.get(under) else { return None };
        if !self.syms.class(c).has_exports || !self.loaded.as_ref().map_or(false, |l| l.is_product_class(c)) {
            return None;
        }
        let t = *self.exports_of(c)?.types.get(&name)?;
        Some(self.type_ref_to_type(t, crate::source::Span::default(), false))
    }

    /// The type member `name` seen through `prefix`: what it equals where the prefix fixes
    /// it, the abstract member otherwise, None where the prefix has no such member.
    pub fn member_type(&mut self, prefix: TypeId, name: Name) -> Option<TypeId> {
        if !self.enter_lookup(prefix, name) {
            return None;
        }
        let prefix = self.stable_root(prefix);
        let found = match self.type_member(prefix, name) {
            Some(MemberInfo::Alias(t)) => Some(t),
            Some(MemberInfo::Bounds(..)) => Some(self.types.mk(Type::Member(prefix, name))),
            None => self.inner_class_member(prefix, name).or_else(|| self.class_param_member(prefix, name)).or_else(|| self.product_exported_type(prefix, name)),
        };
        self.leave_lookup();
        if self.dep_depth == 0 && self.dep_exhausted {
            return Some(ERROR);
        }
        found
    }

    fn leave_lookup(&mut self) {
        self.dep_depth -= 1;
        self.lookups.pop();
    }

    /// Whether the bounds of the member `name` through `prefix` are being resolved up the stack.
    pub(super) fn bounds_lookup_in_progress(&self, prefix: TypeId, name: Name) -> bool {
        let prefix = self.canon(prefix);
        self.lookups.iter().any(|&(p, n, bounds)| bounds && p == prefix && n == name)
    }

    /// Starts the step budget for a dependent comparison made outside any lookup; a cycle met
    /// under it is reported at the member on either side, if one is a member.
    pub(super) fn start_lookup_budget(&mut self, a: TypeId, b: TypeId) {
        self.dep_budget = MAX_STEPS;
        self.dep_exhausted = false;
        self.dep_root = match (self.types.get(a), self.types.get(b)) {
            (Type::Member(p, n), _) | (_, Type::Member(p, n)) => (p, n),
            _ => (a, crate::names::EMPTY),
        };
    }

    /// Counts a lookup against the depth and the step budget of the outermost one under way;
    /// false, with the cycle reported, once either is used up.
    fn enter_lookup(&mut self, prefix: TypeId, name: Name) -> bool {
        // A lookup that branches at every level (members defined through each other's paths)
        // is bounded by the number of steps as well as by the depth.
        if self.dep_depth == 0 {
            self.dep_budget = MAX_STEPS;
            self.dep_root = (prefix, name);
            self.dep_exhausted = false;
        }
        if self.dep_depth >= MAX_DEPTH || self.dep_budget == 0 {
            let (root, root_name) = self.dep_root;
            self.report_member_cycle(root, root_name, false);
            return false;
        }
        self.dep_budget -= 1;
        self.dep_depth += 1;
        self.lookups.push((self.canon(prefix), name, false));
        true
    }

    /// A class nested in the object or class a path leads to: `q.reflect.Symbol` for
    /// `q: Quotes`, whose `reflect` is an object.
    pub fn nested_class_through(&mut self, prefix: TypeId, name: Name) -> Option<ClassId> {
        let under = if self.types.is_path(prefix) { self.path_underlying(prefix) } else { prefix };
        let under = self.dealias(under);
        let c = match self.types.get(under) {
            // A member of an intersection is one of either part (dotty's `AndType` member
            // lookup): `coll.AggregationFramework` of a `GenericCollection[P] & Commands`.
            Type::Inter(a, b) => return self.nested_class_through(a, name).or_else(|| self.nested_class_through(b, name)),
            Type::Refined(parent, _) => return self.nested_class_through(parent, name),
            _ => self.types.named_class(under)?,
        };
        self.complete_class(c);
        if let Some(&n) = self.syms.class(c).nested.get(&name) {
            return Some(n);
        }
        // A class a base declares (`Cache` of `TypeModule`, through the object `Type`); an
        // opaque type of a trait is the object's own copy of it.
        let bases: Vec<ClassId> = self.syms.class(c).base_types.iter().map(|&(b, _)| b).filter(|&b| b != c).collect();
        let found = bases.into_iter().find_map(|b| {
            self.complete_class(b);
            self.syms.class(b).nested.get(&name).copied()
        });
        // An export's type forwarder of a class, the class's companion as a term of the class
        // (`exported_alias_class`).
        let Some(n) = found else { return self.class_exported_alias_term(c, name) };
        if self.is_opaque_path_class(n) && self.syms.class(c).kind == ClassKind::Object {
            return Some(self.derived_opaque(n, c));
        }
        Some(n)
    }

    /// A class that a base of `c` declares, which `c` names as a member: dotty's constructor
    /// proxy for it is a member of that base (`NamerOps.addConstructorProxies`), inherited as
    /// any (`Box(x)` in an object extending the trait that declares `class Box`). Only a class
    /// that needs a proxy has one (`needs_constructor_proxy`). A base not yet completed is not
    /// completed for it; an opaque type's stand-in is none.
    pub fn inherited_nested_class(&mut self, c: ClassId, name: Name) -> Option<ClassId> {
        // No base declares a class or a type member: nothing to look for (`inherits_types`).
        if !self.syms.class(c).inherits_types {
            return None;
        }
        self.inherited_named.current();
        if let Some(&(at, found)) = self.inherited_named.nested.get(&(c, name)) {
            if !crate::symbols::type_member_written_since(name, at) {
                return found;
            }
        }
        self.inherited_nested_class_found(c, name)
    }

    /// `inherited_nested_class` where nothing is kept for the name yet.
    #[inline(never)]
    fn inherited_nested_class_found(&mut self, c: ClassId, name: Name) -> Option<ClassId> {
        let stamp = crate::symbols::type_member_stamp();
        // A name no base declares is no class of theirs, without a search (dotty's `memberNames`).
        let found = if self.bases_declare(c, name) { self.inherited_nested_class_uncached(c, name) } else { None };
        self.inherited_named.nested.insert((c, name), (stamp, found));
        found
    }

    /// Whether a base of `c` may declare a nested class or a type alias `name`: the names its bases
    /// declare, collected once per class (dotty's `memberNames`), answer for a name none of them has,
    /// unless a table took one of its bucket since.
    pub(super) fn bases_declare(&mut self, c: ClassId, name: Name) -> bool {
        let bases = self.syms.class(c).base_types.len();
        if !self.inherited_named.names.get(&c).is_some_and(|&(_, n, _)| n == bases) {
            let stamp = crate::symbols::type_member_stamp();
            let mut names: FxMap<Name, ()> = FxMap::default();
            for i in 1..bases {
                let b = self.syms.class(c).base_types[i].0;
                let info = self.syms.class(b);
                names.extend(info.nested.keys().map(|&n| (n, ())));
                names.extend(info.type_aliases.keys().map(|&n| (n, ())));
            }
            self.inherited_named.names.insert(c, (stamp, bases, names));
        }
        let (stamp, _, names) = &self.inherited_named.names[&c];
        names.contains_key(&name) || crate::symbols::type_member_written_since(name, *stamp)
    }

    fn inherited_nested_class_uncached(&mut self, c: ClassId, name: Name) -> Option<ClassId> {
        let n = self.syms.class(c).base_types.len();
        for i in 1..n {
            let b = self.syms.class(c).base_types[i].0;
            let info = self.syms.class(b);
            if info.nested.is_empty() {
                continue;
            }
            if let Some(&k) = info.nested.get(&name) {
                return self.needs_constructor_proxy(k).then_some(k);
            }
        }
        None
    }

    /// Whether the class `k` is applied through its constructor where its name is a term, dotty's
    /// `NamerOps.needsConstructorProxies`: no trait, abstract class or object, none with a companion
    /// object. A case class nested in a class has no companion object in teq; its creator
    /// application is what the companion's synthetic `apply` would make.
    pub fn needs_constructor_proxy(&self, k: ClassId) -> bool {
        let info = self.syms.class(k);
        // A companion the typer made for a case class (`ClassInfo::made_companion`) declares no
        // `apply`: the class's creation stands for it.
        let companion = info.companion.filter(|&m| !(self.syms.class(m).made_companion && self.syms.class(m).def.is_none()));
        info.kind == ClassKind::Class && info.mods & crate::ast::mods::ABSTRACT == 0 && companion.is_none() && !self.is_opaque_path_class(k)
    }

    /// Whether the class `k` has a synthesized `apply`: a case class that is not abstract, which has
    /// no constructor proxy (`NamerOps.NoConstructorProxyNeededFlags` holds `Case`). Its name applied,
    /// and its `apply` written, named as a value or eta-expanded, is the member `Desugar.classDef`
    /// gives the companion: the primary constructor's parameters and access and nothing else
    /// (`Worker::construct`).
    pub fn synthesized_apply(&self, k: ClassId) -> bool {
        let info = self.syms.class(k);
        info.kind == ClassKind::Class && info.mods & crate::ast::mods::CASE != 0 && info.mods & crate::ast::mods::ABSTRACT == 0
    }

    /// The path a path stands for: a val declared with a singleton type (`val b: a.type`)
    /// names that path, so `b.T` is `a.T`.
    pub(super) fn stable_root(&mut self, p: TypeId) -> TypeId {
        let mut p = p;
        for _ in 0..MAX_DEPTH {
            if !matches!(self.types.get(p), Type::Term(_) | Type::Select(..)) {
                return p;
            }
            let under = self.path_underlying(p);
            if !self.types.is_path(under) {
                return p;
            }
            p = under;
        }
        p
    }

    /// The alias or bounds of the type member `name` through `prefix`, both as seen from it.
    pub fn type_member(&mut self, prefix: TypeId, name: Name) -> Option<MemberInfo> {
        if !self.enter_lookup(prefix, name) {
            return None;
        }
        let found = match self.types.get(prefix) {
            // `C.this` has the members of the self type as well, seen from `C.this`: they are
            // path-dependent through it, and only a receiver that is the self type resolves them.
            Type::This(c) => self.member_in_class(c, EMPTY_LIST, name, prefix).or_else(|| {
                let k = self.self_type_member_class(c, name)?;
                self.member_in_class(k, EMPTY_LIST, name, prefix)
            }),
            Type::Class(c, args) => self.member_in_class(c, args, name, prefix).or_else(|| if self.bounds_projections > 0 { self.class_param_projection(c, args, name) } else { None }),
            // The refinement class's `this` while the refinement's members are resolved.
            Type::RecThis(k) => self.refine_scope_member(k, name, prefix),
            _ => {
                let under = self.path_underlying(prefix);
                self.member_in_type(under, name, prefix)
            }
        };
        self.leave_lookup();
        // An alias that comes back to itself through the members it names (`type A = z.B` and
        // `type B = z.A` on two sides of `z`'s type) is a cycle.
        if matches!(found, Some(MemberInfo::Alias(x)) if matches!(self.types.get(x), Type::Member(p, n) if self.same_type(p, prefix) && n == name)) {
            self.dep_exhausted = true;
            self.report_member_cycle(prefix, name, true);
        }
        if self.dep_depth == 0 && self.dep_exhausted {
            return Some(MemberInfo::Alias(ERROR));
        }
        found
    }

    /// `C[.., ?, ..]#A` for `A` a type parameter of the class `C` whose argument is a wildcard: the argument's bounds,
    /// as `SingleDenotation.asSeenFrom` gives a class type parameter seen from an application (`argForParam` with
    /// `widenAbstract`), the parameter's own bounds intersected with them where those name none of the class's
    /// parameters and the intersection is provably nonempty (`normalizedArgBounds`, Denotations.scala 1146-1162 at
    /// 3.8.4). Asked only by a bounds check (`bounds_projections`), whose `<app>#A` it is.
    fn class_param_projection(&mut self, c: ClassId, args: crate::types::TList, name: Name) -> Option<MemberInfo> {
        self.unmade_read(c, self.types.items(args).len());
        let tparams = self.syms.class(c).tparams.clone();
        let i = tparams.iter().position(|&p| self.syms.tparam(p).name == name)?;
        let arg = *self.types.items(args).get(i)?;
        // A point argument (a wildcard of equal ends is one) is itself.
        let Some((alo, ahi)) = self.types.wild_bounds(arg) else { return Some(MemberInfo::Alias(arg)) };
        // A variant parameter's wildcard is its end at the parameter's variance: `C[? >: Int, String]` for
        // `class C[+A, B <: A]` builds, `Co[? <: Int, String]` is refused against `Int`.
        match self.syms.tparam(tparams[i]).variance {
            1 => return Some(MemberInfo::Alias(ahi)),
            -1 => return Some(MemberInfo::Alias(alo)),
            _ => {}
        }
        let (dlo, dhi) = (self.syms.tparam(tparams[i]).lower, self.syms.tparam(tparams[i]).upper);
        if self.types.names_tparam_mapped(dlo, &tparams) || self.types.names_tparam_mapped(dhi, &tparams) {
            return Some(MemberInfo::Bounds(alo, ahi));
        }
        let lo = if self.canon(dlo) == NOTHING {
            alo
        } else if self.canon(alo) == NOTHING {
            dlo
        } else {
            self.types.union(dlo, alo)
        };
        let hi = if self.canon(dhi) == ANY {
            ahi
        } else if self.canon(ahi) == ANY {
            dhi
        } else {
            self.types.inter(dhi, ahi)
        };
        Some(if self.frozen_sub(lo, hi) { MemberInfo::Bounds(lo, hi) } else { MemberInfo::Bounds(alo, ahi) })
    }

    /// A lookup that never ends: members defined through each other across the traits a class
    /// mixes in (`type A = B` with `type B = A`). Reported once per member, at its class.
    #[cold]
    fn report_member_cycle(&mut self, prefix: TypeId, name: Name, at_use: bool) {
        // The class is read off the prefix without another lookup, which the spent budget
        // would cut short again.
        let c = match self.types.get(prefix) {
            Type::This(c) | Type::Class(c, _) => c,
            Type::Term(_) | Type::Select(..) if at_use && self.cycle_at_use.is_some() => {
                self.cycle_at_use = Some(true);
                return;
            }
            Type::Term(s) | Type::Select(_, s) => match self.syms.sym(s).owner {
                Owner::Class(c) => c,
                _ => return,
            },
            _ => return,
        };
        if self.member_cycles.contains(&(c, name)) {
            return;
        }
        self.told_once("a cyclic alias");
        self.member_cycles.push((c, name));
        let (file, span) = {
            let i = self.syms.class(c);
            (i.file, i.span)
        };
        let msg = format!(
            "illegal cyclic type reference: alias {}.{} of type {} refers back to the type itself",
            self.name_str(self.syms.class(c).name),
            self.name_str(name),
            self.name_str(name)
        );
        self.diags.error(file, span, msg);
    }

    fn member_in_type(&mut self, t: TypeId, name: Name, prefix: TypeId) -> Option<MemberInfo> {
        let t = self.dealias(t);
        match self.types.get(t) {
            Type::Rec(body) => {
                let found = self.member_in_type(body, name, prefix)?;
                Some(self.opened_member(found, prefix))
            }
            Type::Refined(parent, r) => match self.types.refinement(r) {
                Refinement::Alias(n, rhs) if n == name => Some(MemberInfo::Alias(rhs)),
                // A refinement's bounds narrow the member its parent has (a `RefinedType`'s
                // member is the parent's denotation `&` the refined info): `ProductOf[B] { type
                // MirroredElemTypes >: A }` has `>: A <: Tuple`.
                Refinement::Bounds(n, lo, hi) if n == name => {
                    let outer = self.member_in_type(parent, name, prefix);
                    Some(self.bounds_meet(lo, hi, outer))
                }
                _ => self.member_in_type(parent, name, prefix),
            },
            Type::Class(c, args) => self.member_in_class(c, args, name, prefix),
            Type::This(c) => self.member_in_class(c, EMPTY_LIST, name, prefix),
            // The class's member, its enclosing classes' parameters the prefix's arguments; their
            // `this` the lookup's prefix leads to (`enclosing_this`).
            Type::Nested(p, class) => {
                let Type::Class(c, args) = self.types.get(class) else { return None };
                let found = self.member_in_class(c, args, name, prefix)?;
                let subst = self.outer_subst(p, c);
                Some(match found {
                    MemberInfo::Alias(t) => MemberInfo::Alias(self.types.subst(t, &subst)),
                    MemberInfo::Bounds(lo, hi) => MemberInfo::Bounds(self.types.subst(lo, &subst), self.types.subst(hi, &subst)),
                })
            }
            Type::Param(p) => {
                let upper = self.syms.tparam(p).upper;
                (upper != ANY).then(|| self.member_in_type(upper, name, prefix)).flatten()
            }
            Type::AppParam(p, args) => {
                let upper = self.app_param_upper(p, args)?;
                self.member_in_type(upper, name, prefix)
            }
            Type::Member(..) | Type::AppMember(..) | Type::Decl(_) => {
                let (_, upper) = self.member_bounds(t);
                (upper != ANY).then(|| self.member_in_type(upper, name, prefix)).flatten()
            }
            Type::Term(_) | Type::Select(..) => {
                let under = self.path_underlying(t);
                self.member_in_type(under, name, prefix)
            }
            Type::Inter(a, b) => match self.member_in_type(a, name, prefix) {
                Some(MemberInfo::Bounds(lo, hi)) => {
                    let other = self.member_in_type(b, name, prefix);
                    Some(self.bounds_meet(lo, hi, other))
                }
                Some(alias @ MemberInfo::Alias(_)) => match self.member_in_type(b, name, prefix) {
                    Some(MemberInfo::Bounds(lo, hi)) => Some(self.bounds_meet(lo, hi, Some(alias))),
                    _ => Some(alias),
                },
                None => self.member_in_type(b, name, prefix),
            },
            Type::Union(..) => {
                let j = self.union_join(t)?;
                self.member_in_type(j, name, prefix)
            }
            _ => None,
        }
    }

    pub(super) fn member_in_parent_of_scope(&mut self, parent: TypeId, name: Name, prefix: TypeId) -> Option<MemberInfo> {
        self.member_in_type(parent, name, prefix)
    }

    /// A member found in the body of a `Rec`, seen through `prefix`: its `RecThis(0)` is the
    /// prefix (`Types.findMember`'s `goRec`, `substRecThis(rt, pre)`), a path or, where the
    /// member is selected from a type, that type (a projection), and each member the prefix then
    /// fixes is replaced by what it equals.
    fn opened_member(&mut self, info: MemberInfo, prefix: TypeId) -> MemberInfo {
        let open = |w: &mut Self, t: TypeId| w.opened_rec(t, prefix);
        match info {
            MemberInfo::Alias(t) => MemberInfo::Alias(open(self, t)),
            MemberInfo::Bounds(lo, hi) => {
                let lo = open(self, lo);
                MemberInfo::Bounds(lo, open(self, hi))
            }
        }
    }

    /// dotty's `ensureStableSingleton` for a comparison with a recursive type: a path is its own
    /// anchor, any other type a skolem of it, a fresh stable value of the type (`SkolemType`; teq's
    /// stand-in a synthetic val, `?`, whose type is `t`), through which its members are seen.
    pub(super) fn rec_anchor(&mut self, t: TypeId) -> TypeId {
        if self.types.is_path(t) {
            return t;
        }
        let name = self.interner.intern("?");
        let file = self.env.file;
        let sym = self.syms.new_sym(name, SymKind::Val, 0, Owner::Local, file, None, crate::source::Span::default());
        let sig = self.value_sig(t);
        let mut s = self.syms.sym_mut(sym);
        s.sig = Some(sig);
        s.state().done_fresh();
        self.types.mk(Type::Term(sym))
    }

    /// dotty's `TypeComparer.fixRecs`: `t` with each recursive type at its top (through
    /// refinements' parents, intersections, unions and what a path or a parameter stands for)
    /// opened at `anchor`; a path or a parameter whose underlying type has none stays itself.
    pub(super) fn fix_recs(&mut self, anchor: TypeId, t: TypeId) -> TypeId {
        if self.semantic {
            if let Some((under, r)) = self.types.form_of(t) {
                return self.fix_recs_form(anchor, t, under, r);
            }
        }
        match self.types.get(t) {
            Type::Rec(body) => {
                let opened = self.opened_rec(body, anchor);
                self.fix_recs(anchor, opened)
            }
            Type::Refined(p, r) => {
                let np = self.fix_recs(anchor, p);
                if np == p { t } else { self.types.mk(Type::Refined(np, r)) }
            }
            Type::Inter(x, y) => {
                let (nx, ny) = (self.fix_recs(anchor, x), self.fix_recs(anchor, y));
                if nx == x && ny == y { t } else { self.types.inter(nx, ny) }
            }
            Type::Union(x, y, _) => {
                let (nx, ny) = (self.fix_recs(anchor, x), self.fix_recs(anchor, y));
                if nx == x && ny == y { t } else { self.types.union(nx, ny) }
            }
            Type::This(_) | Type::Term(_) | Type::Select(..) => {
                let under = self.path_underlying(t);
                if under == t {
                    return t;
                }
                let fixed = self.fix_recs(anchor, under);
                if fixed == under { t } else { fixed }
            }
            Type::Param(p) => {
                let upper = self.syms.tparam(p).upper;
                if upper == ANY {
                    return t;
                }
                let fixed = self.fix_recs(anchor, upper);
                if fixed == upper { t } else { fixed }
            }
            _ => t,
        }
    }

    #[cold]
    #[inline(never)]
    fn fix_recs_form(&mut self, anchor: TypeId, t: TypeId, under: TypeId, r: crate::types::RetainId) -> TypeId {
        self.map_form(&[super::FORM_FIX_RECS, anchor.0], t, under, r, &mut |w, x| w.fix_recs(anchor, x))
    }

    /// The body of a `Rec` opened at `prefix`, each member the prefix fixes replaced by what it
    /// equals.
    pub(super) fn opened_rec(&mut self, body: TypeId, prefix: TypeId) -> TypeId {
        let opened = self.types.open_rec(body, prefix);
        if opened == body { body } else { self.fix_members_through(opened, prefix) }
    }

    /// `t` with each member seen through `prefix` replaced by what the prefix makes of it: an
    /// opened refinement's `prefix.T` for its own `RecThis(0).T`.
    fn fix_members_through(&mut self, t: TypeId, prefix: TypeId) -> TypeId {
        if !self.types.has_paths(t) {
            return t;
        }
        if self.semantic {
            if let Some((under, r)) = self.types.form_of(t) {
                return self.fix_members_through_form(t, prefix, under, r);
            }
        }
        match self.types.get(t) {
            // A member named inside its own expansion stays named, as a class's match type alias
            // does (`Type::Alias`): its cases name it (`h *: OutInner[t]`), and it is reduced
            // where it is applied, one step at a time.
            Type::Member(p, n) if self.same_type(p, prefix) && self.lookups.iter().any(|&(q, m, _)| self.same_type(q, prefix) && m == n) => t,
            Type::Member(p, n) if self.same_type(p, prefix) => self.member_type(prefix, n).unwrap_or(t),
            // A val selected through the prefix is the prefix's member of its name (a
            // `TermRef`'s denotation, made again on its new prefix): `k.a` of `K`'s `a`, which
            // overrides the parent's the refinement named.
            Type::Select(p, s) if self.same_type(p, prefix) => {
                let name = self.syms.sym(s).name;
                let mut under = if self.types.is_path(prefix) { self.widen_path(prefix) } else { prefix };
                // The class part: a refinement's own members are not re-resolved, and a
                // recursive one is not opened again.
                loop {
                    under = self.dealias(under);
                    match self.types.get(under) {
                        Type::Rec(body) => under = body,
                        Type::Refined(p, _) => under = p,
                        _ => break,
                    }
                }
                match self.find_member(under, name) {
                    Some((m, _)) if m != s && matches!(self.syms.sym(m).kind, SymKind::Val | SymKind::Given) && !self.syms.sym(m).by_name => self.types.mk(Type::Select(prefix, m)),
                    _ => t,
                }
            }
            _ => {
                let types = self.types.clone();
                let mut parts = Vec::new();
                types.map_parts(t, &mut |x| {
                    parts.push(x);
                    x
                });
                let fixed: Vec<TypeId> = parts.iter().map(|&x| self.fix_members_through(x, prefix)).collect();
                if fixed == parts {
                    return t;
                }
                let mut next = fixed.into_iter();
                types.map_parts(t, &mut |x| next.next().unwrap_or(x))
            }
        }
    }

    #[cold]
    #[inline(never)]
    fn fix_members_through_form(&mut self, t: TypeId, prefix: TypeId, under: TypeId, r: crate::types::RetainId) -> TypeId {
        self.map_form(&[super::FORM_FIX_MEMBERS, prefix.0], t, under, r, &mut |w, x| w.fix_members_through(x, prefix))
    }

    /// An intersection's member declared abstract on one side and `other` on the other: an
    /// alias within the bounds implements it, one outside them intersects with them
    /// (`>: x | lo <: x & hi`), as scalac's `&` of a `TypeBounds` and a `TypeAlias`, and two
    /// bounds meet (`>: lo | lo2 <: hi & hi2`).
    fn bounds_meet(&mut self, lo: TypeId, hi: TypeId, other: Option<MemberInfo>) -> MemberInfo {
        match other {
            Some(MemberInfo::Alias(x)) if self.alias_within(x, lo, hi) => MemberInfo::Alias(x),
            Some(MemberInfo::Alias(x)) => {
                let lo = if lo == NOTHING { x } else { self.types.union(x, lo) };
                MemberInfo::Bounds(lo, self.types.inter(x, hi))
            }
            Some(MemberInfo::Bounds(lo2, hi2)) => {
                // `TypeBounds.&` (Types.scala), as `Denotations.infoMeet` meets two members'
                // bounds: the pair that lies within the other, frozen (`frozen_<:<`), else the
                // lower bounds joined and the upper bounds met; bounds that conflict
                // (`X >: String` with `X <: Int`) stay as they are, which `CheckRealizable`
                // reports (`HasProblemBounds`).
                let mark = self.snapshot();
                let that_within = (lo == NOTHING || self.is_sub(lo, lo2)) && (hi == ANY || self.is_sub(hi2, hi));
                self.rollback(&mark);
                if that_within {
                    return MemberInfo::Bounds(lo2, hi2);
                }
                let this_within = (lo2 == NOTHING || self.is_sub(lo2, lo)) && (hi2 == ANY || self.is_sub(hi, hi2));
                self.rollback(&mark);
                if this_within {
                    return MemberInfo::Bounds(lo, hi);
                }
                let met_lo = if lo == NOTHING { lo2 } else if lo2 == NOTHING || lo2 == lo { lo } else { self.types.union(lo, lo2) };
                let met_hi = if hi == ANY { hi2 } else if hi2 == ANY || hi2 == hi { hi } else { self.types.inter(hi, hi2) };
                MemberInfo::Bounds(met_lo, met_hi)
            }
            None => MemberInfo::Bounds(lo, hi),
        }
    }

    fn alias_within(&mut self, x: TypeId, lo: TypeId, hi: TypeId) -> bool {
        let mark = self.snapshot();
        let within = (hi == ANY || self.is_sub(x, hi)) && (lo == NOTHING || self.is_sub(lo, x));
        if !within {
            self.rollback(&mark);
        }
        within
    }

    /// The member `name` of the class `c` applied to `args`, through its own declarations and
    /// those it inherits, as seen from `prefix`.
    fn member_in_class(&mut self, c: ClassId, args: TList, name: Name, prefix: TypeId) -> Option<MemberInfo> {
        self.complete_class(c);
        // The first definition in the linearisation, unless a later one is an alias where it
        // is abstract: an alias implements the abstract members of every trait mixed in.
        let mut found = None;
        let bases: Vec<(ClassId, TypeId)> = self.met_base_types(c);
        for (b, bt) in bases {
            // A jar's class enters its members as it completes, a parent of a complete class
            // not necessarily so: completed here, as dotty's member lookup completes the
            // base classes it walks.
            if b != c && self.syms.class(b).def.is_none() && self.syms.class(b).state() != Completion::Done {
                self.complete_class(b);
            }
            if let Some(&a) = self.syms.class(b).type_aliases.get(&name) {
                // A private member of a base class is no member of the class (dotty's
                // `MissingType`: "a private member in a base class").
                if b != c && self.private_alias(a) {
                    continue;
                }
                let concrete = !self.syms.aliases[a.idx()].is_abstract();
                if found.is_none() || concrete {
                    found = Some((b, a, bt));
                }
                if concrete {
                    break;
                }
            }
        }
        let (b, a, bt) = found?;
        // A member whose own bounds this thread is resolving is named in them (`type T <:
        // Ordered[T]`): the bounds it has so far are what such a reference needs. Another worker's
        // completion is waited for, its record until then the namer's placeholder. An alias named
        // in its own right-hand side is a cycle, which completing it again reports.
        if self.syms.alias(a).state() != Completion::Done {
            if self.forked {
                self.order_alias_readers(a);
            }
            let info = self.syms.alias(a);
            if info.state() != Completion::InProgress || !info.state().mine() || !info.is_abstract() {
                self.complete_alias(a);
            }
        }
        let (mut rhs, mut bounds, tparams) = {
            let i = &self.syms.aliases[a.idx()];
            (i.rhs, i.bounds, i.tparams.clone())
        };
        if bounds.is_some() && self.syms.class(b).kind == ClassKind::Object {
            let decl = self.types.mk(Type::Decl(a));
            return Some(MemberInfo::Alias(decl));
        }
        // The declaration is in terms of `b`'s parameters, which `bt` states in terms of `c`'s,
        // and of `b`'s own `this`.
        let mut subst = self.owner_subst(bt);
        if args != EMPTY_LIST {
            self.settle_class(c);
            let outer: Subst = self.syms.class(c).tparams.iter().copied().zip(self.types.items(args).iter().copied()).collect();
            for (_, t) in subst.iter_mut() {
                *t = self.types.subst(*t, &outer);
            }
        }
        // A match-type alias is kept by name for its recursion, so one whose cases name the
        // class's parameters (`Kind`'s `LiftP` over `Mono`, `Head` and `Tail`) is copied with
        // them seen through the prefix, once per prefix.
        if self.is_match_alias(a) {
            let body = self.alias_body(a);
            let seen_body = self.types.subst(body, &subst);
            let seen_body = self.as_seen_from(seen_body, prefix, c);
            let alias = if seen_body != body { self.derived_match_alias(a, prefix, &subst, c) } else { a };
            return Some(MemberInfo::Alias(self.match_alias_ctor(alias)));
        }
        if !tparams.is_empty() && rhs != ERROR {
            // A bound of the alias's own parameters that names a parameter of the class
            // (`type ProductGeneric[O <: Kind.this.Up]` seen through `K0 extends Kind[Any, ..]`)
            // is seen through the prefix too, on fresh parameters.
            let bound_seen = |t: &mut Self, b: TypeId| -> TypeId {
                let b = t.types.subst(b, &subst);
                t.as_seen_from(b, prefix, c)
            };
            let bounds_through_prefix = tparams.iter().any(|&p| {
                let (lo, hi) = (self.syms.tparam(p).lower, self.syms.tparam(p).upper);
                bound_seen(self, lo) != lo || bound_seen(self, hi) != hi
            });
            let ps: Vec<TypeId> = if bounds_through_prefix {
                let fresh: Vec<TParamId> = tparams
                    .iter()
                    .map(|&p| {
                        let info = self.syms.tparam(p);
                        let (name, variance, arity, lo, hi) = (info.name, info.variance, info.arity, info.lower, info.upper);
                        let q = self.syms.new_tparam(name, variance);
                        self.syms.tparams[q.idx()].arity = arity;
                        self.syms.tparams[q.idx()].lower = bound_seen(self, lo);
                        self.syms.tparams[q.idx()].upper = bound_seen(self, hi);
                        q
                    })
                    .collect();
                let renaming: Subst = tparams.iter().zip(&fresh).map(|(&p, &q)| (p, self.types.param(q))).collect();
                rhs = self.types.subst(rhs, &renaming);
                fresh.iter().map(|&q| self.types.param(q)).collect()
            } else {
                tparams.iter().map(|&p| self.types.param(p)).collect()
            };
            let l = self.types.list(&ps);
            rhs = self.types.mk(Type::Lambda(l, rhs));
        }
        let own = b == c;
        let seen = |t: &mut Self, ty: TypeId| {
            let ty = t.types.subst(ty, &subst);
            let ty = if own { t.own_seen_from(ty, prefix, c) } else { t.as_seen_from(ty, prefix, c) };
            t.seen_from_outer_path(ty, prefix, c)
        };
        if let Some((lo, hi)) = bounds.as_mut() {
            if let Some(entry) = self.lookups.iter_mut().rev().find(|(_, n, _)| *n == name) {
                entry.2 = true;
            }
            *lo = seen(self, *lo);
            *hi = seen(self, *hi);
            return Some(MemberInfo::Bounds(*lo, *hi));
        }
        Some(MemberInfo::Alias(seen(self, rhs)))
    }

    /// `t`, a member of the object `c` nested in a class, seen through the path `p.o` to it: the
    /// enclosing class's `this` is `p` (`Exs.this.Type` in `Mod.this.ExistentialType.Bounded`
    /// for `Mod` whose self type derives from `Exs`), scalac's `asSeenFrom` one class out.
    fn seen_from_outer_path(&mut self, t: TypeId, prefix: TypeId, c: ClassId) -> TypeId {
        let Type::Select(p, s) = self.types.get(prefix) else { return t };
        let Owner::Class(k) = self.syms.class(c).owner else { return t };
        if self.syms.sym(s).owner != Owner::Class(k) || !self.types.has_paths(t) {
            return t;
        }
        self.as_seen_from(t, p, k)
    }

    /// The copy of the match-type alias `a` seen through `prefix`: its own parameters fresh
    /// with their bounds seen, its cases with the owner's parameters and `this` substituted,
    /// its recursion pointing at the copy.
    fn derived_match_alias(&mut self, a: AliasId, prefix: TypeId, subst: &Subst, c: ClassId) -> AliasId {
        let key = (a, self.canon(prefix));
        if let Some(&d) = self.derived_aliases.get(&key) {
            debug_assert!(!(self.forked && self.syms.aliases.holding() && a.0 < crate::arena::LOCAL_BASE) || d.0 < crate::arena::LOCAL_BASE, "the loader's lock holder found a worker's own copy of a shared match alias");
            return d;
        }
        // In a forked build a shared alias's copy is the base's, made under the loader's lock over
        // the caller's types exported (the canonicalisation rule): one
        // alias for the worker and its holder, a shared record every view reads, which the memo
        // keeps under the caller's prefix as well; a worker's own copy would reach the library
        // bodies the holder types into the shared trees, which no merge renumbers.
        if self.forked && !self.syms.aliases.holding() && a.0 < crate::arena::LOCAL_BASE && c.0 < crate::arena::LOCAL_BASE {
            let d = self.with_loader(|w| {
                let view = w.types.view_here();
                let base_prefix = w.types.translate(view, prefix);
                let base_subst: Subst = subst.iter().map(|&(p, t)| (p, w.types.translate(view, t))).collect();
                w.derived_match_alias(a, base_prefix, &base_subst, c)
            });
            self.derived_aliases.insert(key, d);
            return d;
        }
        let (name, owner, file, tparams, deprecated) = {
            let i = &self.syms.aliases[a.idx()];
            (i.name, i.owner, i.file, i.tparams.clone(), i.deprecated)
        };
        let rhs = self.alias_body(a);
        let d = AliasId(self.syms.aliases.len() as u32);
        let js = self.syms.aliases[a.idx()].js;
        self.syms.aliases.push(AliasInfo { upper_through_alias: false, unchecked_override: false, name, owner, file, def: None, tparams: Vec::new(), rhs: ERROR, bounds: None, deprecated, js, exported: false, declared_rhs: crate::tir::NO_TYPE, completion_noted: false });
        self.syms.alias_cells.set(d.0, Completion::Done);
        self.derived_aliases.insert(key, d);
        let seen = |t: &mut Self, ty: TypeId| -> TypeId {
            let ty = t.types.subst(ty, subst);
            t.as_seen_from(ty, prefix, c)
        };
        let fresh: Vec<TParamId> = tparams
            .iter()
            .map(|&p| {
                let info = self.syms.tparam(p);
                let (n, variance, arity, lo, hi) = (info.name, info.variance, info.arity, info.lower, info.upper);
                let q = self.syms.new_tparam(n, variance);
                self.syms.tparams[q.idx()].arity = arity;
                self.syms.tparams[q.idx()].lower = seen(self, lo);
                self.syms.tparams[q.idx()].upper = seen(self, hi);
                q
            })
            .collect();
        let renaming: Subst = tparams.iter().zip(&fresh).map(|(&p, &q)| (p, self.types.param(q))).collect();
        let body = self.types.subst(rhs, &renaming);
        let body = seen(self, body);
        let body = self.redirect_alias(body, a, d);
        let info = &mut self.syms.aliases[d.idx()];
        info.tparams = fresh;
        info.rhs = body;
        d
    }

    /// An opaque type declared in a class or trait is marked as naming its owner's `this`, so
    /// that a member's type seen from an object deriving from the owner has the object's own
    /// copy of it (`opaque_seen_from`).
    pub(super) fn mark_opaque_in_class(&mut self, c: ClassId) {
        if let Owner::Class(o) = self.syms.class(c).owner {
            if !matches!(self.syms.class(o).kind, ClassKind::Object | ClassKind::Builtin) {
                self.types.mark_path_class(c);
            }
        }
    }

    /// The opaque type `c` of a class or trait as the rebase sees it: through a prefix that is
    /// an object deriving from its owner, the object's copy, whose implicit scope is the
    /// object's, as scalac's `HtmlTagOf.Tag` has the prefix `HtmlTagOf` among its anchors.
    fn opaque_seen_from(&mut self, c: ClassId, r: &Rebase) -> ClassId {
        let Some((k, prefix)) = r.this_of else { return c };
        let Owner::Class(o) = self.syms.class(c).owner else { return c };
        let through = k == o || (!r.own && self.syms.class(k).base_types.iter().any(|&(b, _)| b == o));
        if !through {
            return c;
        }
        let under = if self.types.is_path(prefix) { self.path_underlying(prefix) } else { prefix };
        match self.types.get(under) {
            Type::Class(m, _) | Type::This(m) if self.syms.class(m).kind == ClassKind::Object => self.derived_opaque(c, m),
            _ => c,
        }
    }

    /// The copy of the opaque type `c`, declared in a class or trait, that the object `m`
    /// deriving from its owner has: owned by `m`, with the owner's parameters as `m` fixes
    /// them in its bounds and underlying type, and opaque everywhere, since scalac keeps an
    /// opaque type transparent in its defining template only.
    pub fn derived_opaque(&mut self, c: ClassId, m: ClassId) -> ClassId {
        // A copy found is every worker's (applied at a release after the class it names); a miss
        // is the lock's to answer, with the lookup made again under it.
        if self.forked {
            if let Some(&d) = self.derived_opaques.get(&(c, m)) {
                return d;
            }
        }
        self.with_loader(|w| w.derived_opaque_unlocked(c, m))
    }

    pub fn derived_opaque_unlocked(&mut self, c: ClassId, m: ClassId) -> ClassId {
        if let Some(&d) = self.derived_opaques.get(&(c, m)) {
            return d;
        }
        self.complete_class(c);
        self.complete_class(m);
        let Owner::Class(o) = self.syms.class(c).owner else { return c };
        let Some(bt) = self.syms.class(m).base_types.iter().find(|&&(b, _)| b == o).map(|&(_, bt)| bt) else { return c };
        let mut subst = self.owner_subst(bt);
        let info = self.syms.class(c);
        let (name, mods, file, span, tparams) = (info.name, info.mods, info.file, info.span, info.tparams.clone());
        let d = self.syms.new_class(name, ClassKind::Opaque, mods, Owner::Class(m), file, None, span);
        self.derived_opaques.insert((c, m), d);
        let fresh: Vec<TParamId> = tparams
            .iter()
            .map(|&p| {
                let info = self.syms.tparam(p);
                let (n, variance, arity) = (info.name, info.variance, info.arity);
                let q = self.syms.new_tparam(n, variance);
                self.syms.tparams[q.idx()].arity = arity;
                q
            })
            .collect();
        subst.extend(tparams.iter().zip(&fresh).map(|(&p, &q)| (p, self.types.param(q))));
        let this_of = |t: &mut Self, ty: TypeId| {
            let ty = t.types.subst(ty, &subst);
            let prefix = t.types.class(m, &[]);
            t.as_seen_from(ty, prefix, m)
        };
        for (&p, &q) in tparams.iter().zip(&fresh) {
            let (lo, hi) = (self.syms.tparam(p).lower, self.syms.tparam(p).upper);
            let (lo, hi) = (this_of(self, lo), this_of(self, hi));
            self.syms.tparams[q.idx()].lower = lo;
            self.syms.tparams[q.idx()].upper = hi;
        }
        let info = self.syms.class(c);
        let (underlying, underlying_js, parents, bases) = (info.underlying, info.underlying_js, info.parents.clone(), info.base_types.clone());
        let underlying = underlying.map(|u| this_of(self, u));
        let parents: Vec<TypeId> = parents.iter().map(|&p| this_of(self, p)).collect();
        let fresh_types: Vec<TypeId> = fresh.iter().map(|&q| self.types.param(q)).collect();
        let own = self.applied_class(d, &fresh_types);
        let mut base_types = vec![(d, own)];
        for &(b, bt) in bases.iter().filter(|&&(b, _)| b != c) {
            base_types.push((b, this_of(self, bt)));
        }
        let mut info = self.syms.class_mut(d);
        info.tparams = fresh;
        info.underlying = underlying;
        info.underlying_js = underlying_js;
        info.parents = parents;
        info.base_types = base_types;
        info.rule_prefix = 0;
        info.state().set(Completion::Done);
        d
    }

    /// `t` with every application of a match-type alias of a generic class whose parameters
    /// `subst` binds (an inline body's `Kind.this.LiftP[F, T]` expanded on `K0`) applying
    /// the copy seen through the class instantiated by the substitution.
    pub fn specialise_aliases(&mut self, t: TypeId, subst: &Subst) -> TypeId {
        // A retained form first: what it is made over and its record mapped, an alias record's alias specialised as a
        // `Type::Alias`'s is.
        if self.semantic {
            if let Some((under, r)) = self.types.form_of(t) {
                return self.specialise_aliases_form(t, subst, under, r);
            }
        }
        match self.types.get(t) {
            Type::Alias(a, args) => {
                let items: Vec<TypeId> = self.types.items(args).to_vec();
                let n: Vec<TypeId> = items.iter().map(|&x| self.specialise_aliases(x, subst)).collect();
                let l = self.types.list(&n);
                let a = self.specialised_alias(a, subst).unwrap_or(a);
                self.types.mk(Type::Alias(a, l))
            }
            Type::Class(k, args) => {
                let items: Vec<TypeId> = self.types.items(args).to_vec();
                let n: Vec<TypeId> = items.iter().map(|&x| self.specialise_aliases(x, subst)).collect();
                self.types.class(k, &n)
            }
            Type::AppParam(p, args) => {
                let items: Vec<TypeId> = self.types.items(args).to_vec();
                let n: Vec<TypeId> = items.iter().map(|&x| self.specialise_aliases(x, subst)).collect();
                let l = self.types.list(&n);
                self.types.mk(Type::AppParam(p, l))
            }
            Type::Lambda(ps, b) => {
                let nb = self.specialise_aliases(b, subst);
                self.types.mk(Type::Lambda(ps, nb))
            }
            Type::Poly(ps, b) => {
                let nb = self.specialise_aliases(b, subst);
                let nps = self.map_poly_bounds(ps, &mut |w, x| w.specialise_aliases(x, subst));
                self.types.mk(Type::Poly(nps, nb))
            }
            Type::Union(x, y, soft) => {
                let (nx, ny) = (self.specialise_aliases(x, subst), self.specialise_aliases(y, subst));
                self.types.union_as(soft, nx, ny)
            }
            Type::Inter(x, y) => {
                let (nx, ny) = (self.specialise_aliases(x, subst), self.specialise_aliases(y, subst));
                self.types.inter(nx, ny)
            }
            _ => t,
        }
    }

    #[cold]
    #[inline(never)]
    fn specialise_aliases_form(&mut self, t: TypeId, subst: &Subst, under: TypeId, r: crate::types::RetainId) -> TypeId {
        let mut ctx = vec![super::FORM_SPECIALISE_ALIASES];
        ctx.extend(subst.iter().flat_map(|&(p, x)| [p.0, x.0]));
        let types = self.types.clone();
        return TypeId(types.in_pass(&ctx, t, || {
            let nu = self.specialise_aliases(under, subst);
            let mut nr = types.map_retention(r, &mut |x| self.specialise_aliases(x, subst));
            if let crate::types::Retention::Alias(a, args) = types.retention(nr) {
                if let Some(b) = self.specialised_alias(a, subst) {
                    nr = types.retain(crate::types::Retention::Alias(b, args));
                }
            }
            types.form_over(t, under, r, nu, nr).0
        }));
    }

    /// The copy of the match-type alias `a` for the owner class instantiated by `subst`, where
    /// the substitution binds a parameter of that class.
    fn specialised_alias(&mut self, a: AliasId, subst: &Subst) -> Option<AliasId> {
        let Owner::Class(k) = self.syms.aliases[a.idx()].owner else { return None };
        self.settle_class(k);
        let tparams = self.syms.class(k).tparams.clone();
        if tparams.is_empty() || !tparams.iter().any(|p| subst.iter().any(|&(q, _)| q == *p)) || !self.is_match_alias(a) {
            return None;
        }
        let args: Vec<TypeId> = tparams.iter().map(|&p| subst.iter().find(|&&(q, _)| q == p).map(|&(_, t)| t).unwrap_or_else(|| self.types.param(p))).collect();
        let prefix = self.types.class(k, &args);
        let owner: Subst = tparams.iter().copied().zip(args.iter().copied()).collect();
        Some(self.derived_match_alias(a, prefix, &owner, k))
    }

    /// `t` with every application of the alias `from` applying `to` instead.
    fn redirect_alias(&mut self, t: TypeId, from: AliasId, to: AliasId) -> TypeId {
        // A retained form first: what it is made over and its record mapped, an alias record of `from` made `to`'s.
        if self.semantic {
            if let Some((under, r)) = self.types.form_of(t) {
                return self.redirect_alias_form(t, from, to, under, r);
            }
        }
        match self.types.get(t) {
            Type::Alias(a, args) => {
                let items: Vec<TypeId> = self.types.items(args).to_vec();
                let n: Vec<TypeId> = items.iter().map(|&x| self.redirect_alias(x, from, to)).collect();
                let l = self.types.list(&n);
                self.types.mk(Type::Alias(if a == from { to } else { a }, l))
            }
            Type::Class(k, args) => {
                let items: Vec<TypeId> = self.types.items(args).to_vec();
                let n: Vec<TypeId> = items.iter().map(|&x| self.redirect_alias(x, from, to)).collect();
                self.types.class(k, &n)
            }
            Type::AppParam(p, args) => {
                let items: Vec<TypeId> = self.types.items(args).to_vec();
                let n: Vec<TypeId> = items.iter().map(|&x| self.redirect_alias(x, from, to)).collect();
                let l = self.types.list(&n);
                self.types.mk(Type::AppParam(p, l))
            }
            Type::AppMember(m, args) => {
                let m = self.redirect_alias(m, from, to);
                let items: Vec<TypeId> = self.types.items(args).to_vec();
                let n: Vec<TypeId> = items.iter().map(|&x| self.redirect_alias(x, from, to)).collect();
                let l = self.types.list(&n);
                self.types.mk(Type::AppMember(m, l))
            }
            Type::Lambda(ps, b) => {
                let nb = self.redirect_alias(b, from, to);
                self.types.mk(Type::Lambda(ps, nb))
            }
            Type::Poly(ps, b) => {
                let nb = self.redirect_alias(b, from, to);
                let nps = self.map_poly_bounds(ps, &mut |w, x| w.redirect_alias(x, from, to));
                self.types.mk(Type::Poly(nps, nb))
            }
            Type::Union(x, y, soft) => {
                let (nx, ny) = (self.redirect_alias(x, from, to), self.redirect_alias(y, from, to));
                self.types.union_as(soft, nx, ny)
            }
            Type::Inter(x, y) => {
                let (nx, ny) = (self.redirect_alias(x, from, to), self.redirect_alias(y, from, to));
                self.types.inter(nx, ny)
            }
            Type::Match(s, m) => {
                let ns = self.redirect_alias(s, from, to);
                let (cases, bound) = {
                    let info = self.types.match_info(m);
                    (info.cases.to_vec(), info.bound)
                };
                let nb = self.redirect_alias(bound, from, to);
                let ncases: Vec<MatchCase> = cases
                    .iter()
                    .map(|k| MatchCase { binders: k.binders, pattern: self.redirect_alias(k.pattern, from, to), body: self.redirect_alias(k.body, from, to) })
                    .collect();
                self.types.match_type(ns, &ncases, nb)
            }
            _ => t,
        }
    }

    #[cold]
    #[inline(never)]
    fn redirect_alias_form(&mut self, t: TypeId, from: AliasId, to: AliasId, under: TypeId, r: crate::types::RetainId) -> TypeId {
        let types = self.types.clone();
        return TypeId(types.in_pass(&[super::FORM_REDIRECT_ALIAS, from.0, to.0], t, || {
            let nu = self.redirect_alias(under, from, to);
            let mut nr = types.map_retention(r, &mut |x| self.redirect_alias(x, from, to));
            if let crate::types::Retention::Alias(a, args) = types.retention(nr) {
                if a == from {
                    nr = types.retain(crate::types::Retention::Alias(to, args));
                }
            }
            types.form_over(t, under, r, nu, nr).0
        }));
    }

    /// The bounds of an abstract member type, `Any` and `Nothing` when it has none.
    pub fn member_bounds(&mut self, t: TypeId) -> (TypeId, TypeId) {
        match self.types.get(t) {
            Type::Member(prefix, name) => match self.type_member(prefix, name) {
                Some(MemberInfo::Bounds(lo, hi)) => (lo, hi),
                Some(MemberInfo::Alias(a)) => (a, a),
                None => (NOTHING, ANY),
            },
            Type::Decl(a) => {
                self.complete_alias(a);
                self.syms.aliases[a.idx()].bounds.unwrap_or((NOTHING, ANY))
            }
            Type::AppMember(m, args) => {
                let (lo, hi) = self.member_bounds(m);
                let items: Vec<TypeId> = self.types.items(args).to_vec();
                let apply = |t: &mut Self, bound: TypeId| match t.types.get(bound) {
                    Type::Lambda(..) | Type::Ctor(_) | Type::Param(_) => t.applied_ctor(bound, &items),
                    _ => bound,
                };
                (apply(self, lo), apply(self, hi))
            }
            _ => (NOTHING, ANY),
        }
    }

    /// The upper bound of an abstract member type, followed through members bounded by
    /// members, or the type itself when it is no member.
    pub fn member_upper(&mut self, t: TypeId) -> TypeId {
        let mut t = t;
        for _ in 0..MAX_DEPTH {
            if !matches!(self.types.get(t), Type::Member(..) | Type::AppMember(..) | Type::Decl(_)) {
                return t;
            }
            let (_, upper) = self.member_bounds(t);
            if upper == t {
                return ANY;
            }
            t = self.deref(upper);
        }
        ANY
    }

    /// The type a path stands for: the declared type of the val or parameter, the class of an
    /// object, `this` of a class.
    /// The literal type of a constant val that is declared wider (`final val x = 1`, `Int` in
    /// teq's signature, `1` in scalac's), which its singleton stands for.
    pub(super) fn constant_type(&mut self, s: SymId, ret: TypeId) -> Option<TypeId> {
        if !self.may_be_constant(s) || matches!(self.types.get(ret), Type::Lit(_)) {
            return None;
        }
        let value = match self.constant_value(s)? {
            crate::tir::TExpr::Int(v) => LitVal::Int(v),
            crate::tir::TExpr::Long(v) => LitVal::Long(v),
            crate::tir::TExpr::Double(v) if self.canon(ret) == self.b.t_float => LitVal::Float((v as f32).to_bits()),
            crate::tir::TExpr::Double(v) => LitVal::Double(v.to_bits()),
            crate::tir::TExpr::Bool(v) => LitVal::Bool(v),
            crate::tir::TExpr::Char(v) => LitVal::Char(v),
            crate::tir::TExpr::Str(id) => LitVal::Str(self.interner.intern(&self.prog.strings[id.idx()])),
            _ => return None,
        };
        Some(self.types.lit(value))
    }

    /// Whether `s` can be a constant: a `final` or `inline` val that is no given.
    fn may_be_constant(&self, s: SymId) -> bool {
        let info = self.syms.sym(s);
        info.kind == SymKind::Val && info.mods & (crate::ast::mods::FINAL | crate::ast::mods::INLINE) != 0 && info.mods & crate::ast::mods::GIVEN == 0
    }

    pub fn path_underlying(&mut self, t: TypeId) -> TypeId {
        match self.types.get(t) {
            Type::This(c) => {
                self.complete_class(c);
                self.syms.this_type(c)
            }
            // A given object is its module: its path widens to its class (through the prefix),
            // as dotty's `TermRef` of a module widens to the module class (`B.u.type` has the
            // members of `given u: T with { .. }`'s body).
            Type::Term(s) if self.syms.sym(s).impl_class.is_some() && self.given_object_type(s).is_some() => self.given_object_type(s).unwrap(),
            Type::Select(p, s) if self.syms.sym(s).impl_class.is_some() && self.given_object_type(s).is_some() => {
                let class = self.given_object_type(s).unwrap();
                self.nested_type(p, class)
            }
            // A val declared as a singleton path widens through that declaration, never its initialiser, which
            // another worker may not have published (`widenTermRefExpr` reads the info alone).
            Type::Term(s) => {
                let ret = self.sig_of(s).ret;
                let path = matches!(self.types.get(ret), Type::Term(_) | Type::Select(..));
                if path { self.deref(ret) } else { self.constant_type(s, ret).unwrap_or_else(|| self.deref(ret)) }
            }
            Type::Select(p, s) => {
                if self.may_be_constant(s) {
                    let declared = self.sig_of(s).ret;
                    let path = matches!(self.types.get(declared), Type::Term(_) | Type::Select(..));
                    if let Some(lit) = (!path).then(|| self.constant_type(s, declared)).flatten() {
                        return lit;
                    }
                }
                let name = self.syms.sym(s).name;
                let under = self.path_underlying(p);
                // A prefix whose type refines the member (`i: Insp { val q: x.type }`) gives
                // it the refinement's type.
                if let Some(Refinement::Val(_, _, ty)) = self.refined_term(under, name) {
                    return ty;
                }
                let ret = self.sig_of(s).ret;
                match self.find_member(under, name) {
                    Some((found, owner_ty)) => {
                        // A member over a path is reloaded by its name, so an override in the
                        // prefix's class gives its info (dotty's `withPrefix`: a member of a class
                        // seen from a path depends on it, `infoDependsOnPrefix`).
                        let (s, ret) = if found != s && self.syms.alternatives(found).is_none() && self.syms.alternatives(s).is_none() { (found, self.sig_of(found).ret) } else { (s, ret) };
                        let subst = self.owner_subst(owner_ty);
                        let ty = self.types.subst(ret, &subst);
                        // A member of the prefix's own class keeps an enclosing class's `this`
                        // it names, whatever the class derives from (dotty's `asSeenFrom` from
                        // the member's owner: `A.this.C` of `class B(x: C) extends A` in `A`).
                        let ty = match self.class_of(under) {
                            Some(c) => {
                                let ty = self.member_seen_from(ty, p, c, s);
                                // A member of an object nested in a class, reached through a path
                                // whose type is that object's (`framework: coll.Framework.type`):
                                // the enclosing class's `this` is the object's prefix (`coll`).
                                if self.types.has_paths(ty) {
                                    let root = self.stable_root(p);
                                    self.seen_from_outer_path(ty, root, c)
                                } else {
                                    ty
                                }
                            }
                            None => ty,
                        };
                        // The outer class's `this` left by a member of an inner class, as a
                        // selection of it is typed (`x.Underlying.type` of a pattern's `x`).
                        if self.types.has_paths(ty) && self.member_of_inner_class(s) {
                            let owner = match self.syms.sym(s).owner {
                                Owner::Class(o) => Some(o),
                                _ => None,
                            };
                            self.seen_from_enclosing_this_of(ty, owner)
                        } else {
                            ty
                        }
                    }
                    None => ret,
                }
            }
            _ => t,
        }
    }

    /// `Types.Type.widen` (Types.scala 1380-1396), with no cap, as dotty's: a path's underlying type widened, but a
    /// `TermRef` whose denotation is overloaded (a symbol with alternatives) kept; a constant its class
    /// (`ConstantType`'s `underlying`), `this` its class; an annotated type's parent widened where that widens, the
    /// annotated type kept where it does not (`stripped`); a variable its instance's (`stripTypeVar`, through
    /// `deref_keeping`). teq's values have no `ExprType`. A path whose underlying type is itself (an erroneous
    /// cycle) is kept.
    pub fn widen_type(&mut self, t: TypeId) -> TypeId {
        let t = self.deref_keeping(t);
        match self.types.get(t) {
            Type::Term(s) | Type::Select(_, s) if self.syms.alternatives(s).is_some() => t,
            Type::Term(_) | Type::Select(..) | Type::This(_) => {
                let under = self.path_underlying(t);
                if under == t {
                    return t;
                }
                self.widen_type(under)
            }
            Type::Lit(_) => self.widen_lit(t),
            Type::Annotated(inner) => {
                let parent = self.deref_keeping(inner);
                let widened = self.widen_type(parent);
                if widened == parent { t } else { widened }
            }
            _ => t,
        }
    }

    /// The widened type of a path or member type: what a value of it is at run time, followed to
    /// its end as `Types.widen` recurses on a `TermRef`'s info; a cycle ends at the completion in
    /// progress it reads, which reads as an error (`CyclicReference`).
    pub fn widen_path(&mut self, t: TypeId) -> TypeId {
        let mut t = self.deref(t);
        // A path met again is a cycle of singletons (`val a: b.type = b; val b: a.type = a`),
        // which the signatures report (`singleton_cycle`): its widening is the error. Brent's
        // walk finds it with no list: a mark moved to the path after each power of two of steps,
        // which a cycle comes back to.
        let (mut mark, mut power, mut steps) = (t, 1u32, 0u32);
        loop {
            match self.types.get(t) {
                Type::This(_) | Type::Term(_) | Type::Select(..) => t = self.path_underlying(t),
                _ => return t,
            }
            t = self.deref(t);
            if t == mark {
                return ERROR;
            }
            steps += 1;
            if steps == power {
                (mark, power, steps) = (t, power.saturating_mul(2), 0);
            }
        }
    }

    /// `t` as seen from `prefix`, an instance of `c`: `C.this` of `c` and of its ancestors
    /// becomes the prefix, and a member seen through it is looked up anew, since the prefix may
    /// fix it.
    pub fn as_seen_from(&mut self, t: TypeId, prefix: TypeId, c: ClassId) -> TypeId {
        if !self.types.has_paths(t) {
            return t;
        }
        self.rebase(t, &Rebase { this_of: Some((c, prefix)), terms: &[], approx: false, own: false, keep: false })
    }

    /// `t`, a member's own declaration in class `c`, as seen from `prefix`: `c.this` becomes
    /// the prefix, an ancestor's `this` stays what it is.
    pub(super) fn own_seen_from(&mut self, t: TypeId, prefix: TypeId, c: ClassId) -> TypeId {
        if !self.types.has_paths(t) {
            return t;
        }
        self.rebase(t, &Rebase { this_of: Some((c, prefix)), terms: &[], approx: false, own: true, keep: false })
    }

    /// `t` with the paths of the parameters in `terms` replaced by the argument paths, a type
    /// member selected on one kept a selection on the argument's path (dotty's
    /// `TypeAssigner.safeSubstParam`), as a reflection shows the type of an application.
    pub fn subst_paths_keeping(&mut self, t: TypeId, terms: &[(SymId, TypeId)]) -> TypeId {
        if terms.is_empty() || !self.types.has_paths(t) {
            return t;
        }
        self.rebase(t, &Rebase { this_of: None, terms, approx: false, own: false, keep: true })
    }

    /// `t` with the paths of the parameters in `terms` replaced by the argument paths.
    pub fn subst_paths(&mut self, t: TypeId, terms: &[(SymId, TypeId)]) -> TypeId {
        if terms.is_empty() || !self.types.has_paths(t) {
            return t;
        }
        self.rebase(t, &Rebase { this_of: None, terms, approx: false, own: false, keep: false })
    }

    /// `t` with every path over one of `params`, and every member seen through one
    /// (`fold.Out` in a candidate's result), replaced by a fresh inference variable; the
    /// members replaced and their variables are appended to `approx`, so that the caller can
    /// bind each variable once the argument's path is known.
    pub fn approx_paths(&mut self, t: TypeId, params: &[SymId], approx: &mut Vec<(TypeId, TypeId)>) -> TypeId {
        if params.is_empty() || !self.types.has_paths(t) {
            return t;
        }
        let terms: Vec<(SymId, TypeId)> = params.iter().map(|&p| (p, self.fresh_var())).collect();
        let mark = self.path_approx.len();
        let out = self.rebase(t, &Rebase { this_of: None, terms: &terms, approx: true, own: false, keep: false });
        approx.extend(self.path_approx.drain(mark..));
        out
    }

    /// The variable standing for a member seen through a parameter's path, one per member.
    fn approx_member(&mut self, t: TypeId) -> TypeId {
        if let Some(&(_, v)) = self.path_approx.iter().find(|&&(m, _)| m == t) {
            return v;
        }
        let v = self.fresh_var();
        self.path_approx.push((t, v));
        v
    }

    /// The signature a term refinement gives its member: a `val`'s is the refinement's type. A
    /// generic member whose bounds the refinement's types no longer hold as its type parameters
    /// do (a path substituted in `A <: c.T`) takes type parameters of those bounds, the types
    /// over them (dotty's `derivedLambdaType` of the `PolyType` `TypeMap.mapOverLambda`
    /// mapped), the same ones for the same refinement.
    pub fn refinement_sig(&mut self, r: Refinement) -> std::sync::Arc<MethodSig> {
        match r {
            Refinement::Val(_, _, ty) => self.value_sig(ty),
            Refinement::Term(_, s, l) => {
                let sig = self.sig_arc(s);
                if self.sig_types(&sig) == l {
                    return sig;
                }
                if let Some(seen) = self.refinement_sigs.get(&(s, l)) {
                    return seen.clone();
                }
                let items = self.types.items(l).to_vec();
                let k = sig.tparams.len();
                let (bounds, rest) = items.split_at((2 * k).min(items.len()));
                let mut seen = (*sig).clone();
                let mut rebound: Subst = Vec::new();
                if let Some((fresh, subst)) = self.rebind_tparams(&sig.tparams, bounds) {
                    seen.tparams = fresh;
                    rebound = subst;
                }
                let mut rest = rest.iter().copied();
                for p in seen.clauses.iter_mut().flat_map(|c| c.params.iter_mut()) {
                    let t = rest.next().unwrap_or(p.ty);
                    p.ty = self.types.subst(t, &rebound);
                }
                let ret = rest.next().unwrap_or(seen.ret);
                seen.ret = self.types.subst(ret, &rebound);
                let seen = std::sync::Arc::new(seen);
                self.refinement_sigs.insert((s, l), seen.clone());
                seen
            }
            Refinement::Alias(..) | Refinement::Bounds(..) => unreachable!("a type refinement has no signature"),
        }
    }

    /// Type parameters of the bounds `bounds` (each one's lower and upper) for `tparams`, where
    /// those are not their own: fresh ones, with the renaming of `tparams` to them, which the
    /// bounds are read under too (an F-bound); None where the bounds are theirs. dotty's
    /// `derivedLambdaType` of a lambda whose parameter infos a map changed.
    pub(super) fn rebind_tparams(&mut self, tparams: &[TParamId], bounds: &[TypeId]) -> Option<(Vec<TParamId>, Subst)> {
        let unchanged = tparams.iter().enumerate().all(|(i, &p)| {
            let info = self.syms.tparam(p);
            bounds.get(2 * i) == Some(&info.lower) && bounds.get(2 * i + 1) == Some(&info.upper)
        });
        if unchanged {
            return None;
        }
        let fresh: Vec<TParamId> = tparams
            .iter()
            .map(|&p| {
                let info = self.syms.tparam(p).clone();
                let q = self.syms.new_tparam(info.name, info.variance);
                let new = &mut self.syms.tparams[q.idx()];
                new.arity = info.arity;
                new.hk_variances = info.hk_variances;
                q
            })
            .collect();
        let renaming: Subst = tparams.iter().zip(&fresh).map(|(&p, &q)| (p, self.types.param(q))).collect();
        for (i, &q) in fresh.iter().enumerate() {
            let lower = bounds.get(2 * i).map_or(NOTHING, |&b| self.types.subst(b, &renaming));
            let upper = bounds.get(2 * i + 1).map_or(ANY, |&b| self.types.subst(b, &renaming));
            let info = &mut self.syms.tparams[q.idx()];
            info.lower = lower;
            info.upper = upper;
        }
        Some((fresh, renaming))
    }

    /// A polymorphic function type's list with its bounds mapped by `f`, its parameters as they
    /// are.
    pub fn map_poly_bounds(&mut self, ps: TList, f: &mut dyn FnMut(&mut Self, TypeId) -> TypeId) -> TList {
        let items = self.types.items(ps).to_vec();
        let k = items.len() / 3;
        let mut mapped = items.clone();
        for x in mapped.iter_mut().skip(k) {
            *x = f(self, *x);
        }
        if mapped == items { ps } else { self.types.list(&mapped) }
    }

    /// `[A <: B] => F`: the polymorphic function type over the parameters `params` (`Param`
    /// types) with the bounds their symbols hold, which the type keeps from then on.
    pub fn poly_type(&mut self, params: &[TypeId], fun: TypeId) -> TypeId {
        let mut items = params.to_vec();
        for &p in params {
            match self.types.get(p) {
                Type::Param(id) => {
                    let info = self.syms.tparam(id);
                    let (lower, upper) = (info.lower, info.upper);
                    items.extend([lower, upper]);
                }
                _ => items.extend([NOTHING, ANY]),
            }
        }
        let l = self.types.list(&items);
        self.types.mk(Type::Poly(l, fun))
    }

    /// The parameters of the polymorphic function type `t` and its function type over them,
    /// the parameters' symbols holding the type's bounds: rebound where the type's bounds are
    /// not theirs (`rebind_tparams`), the same ones for the same type.
    pub fn poly_binders(&mut self, t: TypeId) -> Option<(Vec<TParamId>, TypeId)> {
        let Type::Poly(l, fun) = self.types.get(t) else { return None };
        let params: Vec<TParamId> = self.types.poly_params(l).iter().filter_map(|&p| match self.types.get(p) {
            Type::Param(id) => Some(id),
            _ => None,
        }).collect();
        let bounds = self.types.poly_bounds(l).to_vec();
        if params.len() * 2 != bounds.len() {
            return Some((params, fun));
        }
        if let Some(seen) = self.poly_rebound.get(&t) {
            return Some(seen.clone());
        }
        let seen = match self.rebind_tparams(&params, &bounds) {
            Some((fresh, renaming)) => (fresh, self.types.subst(fun, &renaming)),
            None => (params, fun),
        };
        self.poly_rebound.insert(t, seen.clone());
        Some(seen)
    }

    /// A method signature's types as a refinement carries them: the bounds of its type
    /// parameters, the parameters clause by clause, then the result. The bounds stand where
    /// every map of the types reaches them, as a `PolyType`'s parameter infos do in dotty's
    /// `TypeMap.mapOverLambda`, and before the parameters, a parameter's position.
    pub fn sig_types(&mut self, sig: &MethodSig) -> TList {
        let bounds = sig.tparams.iter().flat_map(|&p| {
            let info = self.syms.tparam(p);
            [info.lower, info.upper]
        });
        let items: Vec<TypeId> = bounds.collect::<Vec<_>>().into_iter().chain(sig.clauses.iter().flat_map(|c| c.params.iter().map(|p| p.ty))).chain([sig.ret]).collect();
        self.types.list(&items)
    }

    fn rebase(&mut self, t: TypeId, r: &Rebase) -> TypeId {
        if self.semantic {
            return self.rebase_retaining(t, r);
        }
        self.rebase_in::<false>(t, r)
    }

    #[cold]
    #[inline(never)]
    fn rebase_retaining(&mut self, t: TypeId, r: &Rebase) -> TypeId {
        self.rebase_in::<true>(t, r)
    }

    #[cold]
    #[inline(never)]
    fn rebase_form(&mut self, t: TypeId, under: TypeId, rr: crate::types::RetainId, r: &Rebase) -> TypeId {
        let mut ctx = match r.this_of {
            Some((c, p)) => vec![1, c.0, p.0],
            None => vec![0],
        };
        ctx.push(r.approx as u32 | (r.own as u32) << 1 | (r.keep as u32) << 2);
        ctx.extend(r.terms.iter().flat_map(|&(s, p)| [s.0, p.0]));
        if let Some(done) = self.form_passes.rebase.get(&ctx, t) {
            return done;
        }
        self.form_passes.rebase.enter();
        let nu = self.rebase(under, r);
        let types = self.types.clone();
        let nr = types.map_retention(rr, &mut |x| self.rebase(x, r));
        let out = types.form_over(t, under, rr, nu, nr);
        self.form_passes.rebase.leave(&ctx, t, out);
        out
    }

    /// `rebase` in a typing whose types may carry retained forms (`FORMS`, the semantic typing) or not.
    fn rebase_in<const FORMS: bool>(&mut self, t: TypeId, r: &Rebase) -> TypeId {
        if !self.types.has_paths(t) {
            return t;
        }
        // A retained form first: what it is made over and its record rebased, the paths only the record names among
        // them (its flags carry them).
        if FORMS {
            let d = self.deref_keeping(t);
            if let Some((under, rr)) = self.types.form_of(d) {
                return self.rebase_form(d, under, rr, r);
            }
        }
        // An annotated type is mapped under its annotation (`TypeMap`'s `derivedAnnotatedType`).
        let t = self.deref_keeping(t);
        if let Type::Annotated(u) = self.types.get(t) {
            let u = self.rebase_in::<FORMS>(u, r);
            return self.types.mk(Type::Annotated(u));
        }
        match self.types.get(t) {
            Type::This(k) => match r.this_of {
                Some((c, prefix)) if k == c => prefix,
                Some((c, prefix)) if !r.own && (self.syms.class(c).base_types.iter().any(|&(b, _)| b == k) || self.self_type_derives(c, k)) => prefix,
                // An enclosing class's `this`, through the prefix of the occurrence of `c` the
                // prefix's type gives (dotty's `toPrefix`), or of a base class of `c` that `k`
                // encloses (`context.InitState` a class extends: `Context.this` in its members
                // is `context`). An object's `this` is no prefix of anything.
                Some((c, prefix)) if self.is_inner_class(c) || self.syms.class(k).kind != ClassKind::Object => {
                    self.enclosing_this(k, c, prefix).unwrap_or(t)
                }
                _ => t,
            },
            // The innermost binding of a parameter wins where an inline method expands inside
            // its own expansion (`mkInstances` for a field's type under `mkInstances`).
            Type::Term(s) => r.terms.iter().rev().find(|&&(p, _)| p == s).map_or(t, |&(_, path)| path),
            Type::Select(p, s) => {
                let np = self.rebase_in::<FORMS>(p, r);
                if np == p {
                    t
                } else if r.approx && matches!(self.types.get(np), Type::Var(_)) {
                    self.approx_member(t)
                } else if self.types.is_path(np) || matches!(self.types.get(np), Type::RecThis(_)) {
                    // A refined type's own member is a path through its self (`RecThis(0).a`).
                    self.types.mk(Type::Select(np, s))
                } else {
                    // The path was replaced by a type: the selection is its member's type, the
                    // one a refinement gives it first (`C { val q: p.type }`), and the member the
                    // type has under the name, as dotty's `TermRef(pre, name)` denotes it: the
                    // object `D1.M` that overrides `val M: Manifest`.
                    let name = self.syms.sym(s).name;
                    if let Some(refined) = self.refined_term(np, name) {
                        return self.refinement_sig(refined).ret;
                    }
                    let object = match self.types.get(np) {
                        Type::Class(c, _) if self.syms.class(c).kind == ClassKind::Object => Some(c),
                        _ => None,
                    };
                    // An alternative of an overloaded name stays itself, as dotty's `TermRef` of a
                    // symbol keeps its denotation under a new prefix (`NamedType.withPrefix`): the
                    // given alternative a given selector forwards alone (`export o.given`).
                    let found = self.find_member(np, name).map(|(f, o)| match self.syms.alternatives(f) {
                        Some(alts) if f != s && alts.contains(&s) => (s, o),
                        _ => (f, o),
                    });
                    match found {
                        // A member read on an object is the path `member_path` gives it (`D2.M`,
                        // `B.U` of a trait's `U`).
                        Some((found, _)) if object.is_some() && matches!(self.syms.sym(found).kind, SymKind::Val | SymKind::Given | SymKind::EnumValue(_)) && !self.syms.sym(found).by_name => {
                            self.object_member_path(object.unwrap(), found)
                        }
                        Some((found, _)) if object.is_some() && matches!(self.syms.sym(found).kind, SymKind::Object(_)) => {
                            let SymKind::Object(c) = self.syms.sym(found).kind else { unreachable!() };
                            self.types.class(c, &[])
                        }
                        Some((found, owner_ty)) => {
                            let ret = self.sig_of(found).ret;
                            let subst = self.owner_subst(owner_ty);
                            let ty = self.types.subst(ret, &subst);
                            self.widen_path(ty)
                        }
                        None => ERROR,
                    }
                }
            }
            Type::Member(p, name) => {
                let np = self.rebase_in::<FORMS>(p, r);
                if np == p {
                    t
                } else if r.approx && matches!(self.types.get(np), Type::Var(_)) {
                    self.approx_member(t)
                } else if r.keep && self.types.is_path(np) {
                    self.types.mk(Type::Member(np, name))
                } else if matches!(self.types.get(np), Type::RecThis(_)) {
                    // A refined type's own member, through its self (`RecThis(0).T`).
                    self.types.mk(Type::Member(np, name))
                } else {
                    let np = self.projection_prefix(np);
                    // The member whose bounds are being resolved names itself through the new
                    // prefix (`type T <: Element[T]` seen from a self-typed trait): by name.
                    if !self.lookups.is_empty() && self.bounds_lookup_in_progress(np, name) {
                        return self.types.mk(Type::Member(np, name));
                    }
                    match self.member_type(np, name) {
                        Some(seen) => seen,
                        None => self.unresolved_member(np, name).unwrap_or(t),
                    }
                }
            }
            Type::AppMember(m, args) => {
                let nm = self.rebase_in::<FORMS>(m, r);
                let items: Vec<TypeId> = self.types.items(args).to_vec();
                let nargs: Vec<TypeId> = items.iter().map(|&a| self.rebase_in::<FORMS>(a, r)).collect();
                if nm == m && nargs == items {
                    t
                } else {
                    self.applied_ctor(nm, &nargs)
                }
            }
            Type::Class(c, args) => {
                let items: Vec<TypeId> = self.types.items(args).to_vec();
                let nargs: Vec<TypeId> = items.iter().map(|&a| self.rebase_in::<FORMS>(a, r)).collect();
                if self.types.is_path_class(c) && self.syms.class(c).kind != ClassKind::Opaque {
                    // An inner class's bare type is its type through its owner's `this`, which
                    // the rebase may move.
                    if let Owner::Class(o) = self.syms.class(c).owner {
                        let this = self.types.mk(Type::This(o));
                        let np = self.rebase_in::<FORMS>(this, r);
                        if np != this {
                            let class = self.types.class(c, &nargs);
                            return self.nested_type(np, class);
                        }
                    }
                }
                let seen = if self.is_opaque_path_class(c) { self.opaque_seen_from(c, r) } else { c };
                if nargs == items && seen == c {
                    t
                } else {
                    self.applied_class(seen, &nargs)
                }
            }
            // An inner class as a type constructor (`Bounded[.., Parameter]`) is its type through
            // its owner's `this` as well: through another prefix, the constructor of `p.C`.
            Type::Ctor(c) if self.syms.class(c).kind != ClassKind::Opaque => {
                let Owner::Class(o) = self.syms.class(c).owner else { return t };
                let this = self.types.mk(Type::This(o));
                let np = self.rebase_in::<FORMS>(this, r);
                if np == this {
                    return t;
                }
                self.inner_class_through(c, np).unwrap_or(t)
            }
            Type::Nested(p, class) => {
                let np = self.rebase_in::<FORMS>(p, r);
                if r.approx && np != p && matches!(self.types.get(np), Type::Var(_)) {
                    return self.approx_member(t);
                }
                let Type::Class(c, args) = self.types.get(class) else { return t };
                let items: Vec<TypeId> = self.types.items(args).to_vec();
                let nargs: Vec<TypeId> = items.iter().map(|&a| self.rebase_in::<FORMS>(a, r)).collect();
                if np == p && nargs == items {
                    return t;
                }
                let class = self.types.class(c, &nargs);
                self.nested_type(np, class)
            }
            Type::AppParam(p, args) => {
                let items: Vec<TypeId> = self.types.items(args).to_vec();
                let nargs: Vec<TypeId> = items.iter().map(|&a| self.rebase_in::<FORMS>(a, r)).collect();
                let l = self.types.list(&nargs);
                self.types.mk(Type::AppParam(p, l))
            }
            Type::AppVar(v, args) => {
                let items: Vec<TypeId> = self.types.items(args).to_vec();
                let nargs: Vec<TypeId> = items.iter().map(|&a| self.rebase_in::<FORMS>(a, r)).collect();
                let l = self.types.list(&nargs);
                self.types.mk(Type::AppVar(v, l))
            }
            Type::Lambda(ps, body) => {
                let nb = self.rebase_in::<FORMS>(body, r);
                self.types.mk(Type::Lambda(ps, nb))
            }
            // The bounds with the function type, as `TypeMap.mapOverLambda` maps both.
            Type::Poly(ps, body) => {
                let nb = self.rebase_in::<FORMS>(body, r);
                let nps = self.map_poly_bounds(ps, &mut |w, x| w.rebase(x, r));
                self.types.mk(Type::Poly(nps, nb))
            }
            Type::Union(a, b, soft) => {
                let (na, nb) = (self.rebase_in::<FORMS>(a, r), self.rebase_in::<FORMS>(b, r));
                self.types.union_as(soft, na, nb)
            }
            Type::Inter(a, b) => {
                let (na, nb) = (self.rebase_in::<FORMS>(a, r), self.rebase_in::<FORMS>(b, r));
                self.types.inter(na, nb)
            }
            Type::Refined(p, rf) => {
                let np = self.rebase_in::<FORMS>(p, r);
                let nrf = match self.types.refinement(rf) {
                    Refinement::Alias(n, rhs) => {
                        let a = Refinement::Alias(n, self.rebase_in::<FORMS>(rhs, r));
                        self.types.refine(a)
                    }
                    Refinement::Bounds(n, lo, hi) => {
                        let b = Refinement::Bounds(n, self.rebase_in::<FORMS>(lo, r), self.rebase_in::<FORMS>(hi, r));
                        self.types.refine(b)
                    }
                    Refinement::Val(n, s, ty) => {
                        let v = Refinement::Val(n, s, self.rebase_in::<FORMS>(ty, r));
                        self.types.refine(v)
                    }
                    Refinement::Term(n, s, l) => {
                        let items: Vec<TypeId> = self.types.items(l).to_vec();
                        let z: Vec<TypeId> = items.into_iter().map(|a| self.rebase_in::<FORMS>(a, r)).collect();
                        let l = self.types.list(&z);
                        self.types.refine(Refinement::Term(n, s, l))
                    }
                };
                self.types.mk(Type::Refined(np, nrf))
            }
            Type::Alias(a, args) => {
                let items: Vec<TypeId> = self.types.items(args).to_vec();
                let nargs: Vec<TypeId> = items.iter().map(|&x| self.rebase_in::<FORMS>(x, r)).collect();
                let l = self.types.list(&nargs);
                self.types.mk(Type::Alias(a, l))
            }
            Type::Match(s, m) => {
                let ns = self.rebase_in::<FORMS>(s, r);
                let (cases, bound) = {
                    let info = self.types.match_info(m);
                    (info.cases.to_vec(), info.bound)
                };
                let nb = self.rebase_in::<FORMS>(bound, r);
                let ncases: Vec<MatchCase> = cases
                    .iter()
                    .map(|c| MatchCase { binders: c.binders, pattern: self.rebase_in::<FORMS>(c.pattern, r), body: self.rebase_in::<FORMS>(c.body, r) })
                    .collect();
                self.types.match_type(ns, &ncases, nb)
            }
            _ => t,
        }
    }

    /// A member seen through a path whose type has no such member (`bus.Subscriber` for a
    /// `bus: ManagedActorClassification` whose self type declares it): a type of its own that
    /// nothing conforms to, as scalac cannot resolve the reference. None where the path's type
    /// is not settled enough to tell.
    fn unresolved_member(&mut self, prefix: TypeId, name: Name) -> Option<TypeId> {
        if !self.types.is_path(prefix) {
            return None;
        }
        let under = self.path_underlying(prefix);
        let under = self.dealias(under);
        let mut parts = vec![under];
        while let Some(t) = parts.pop() {
            match self.types.get(t) {
                Type::Class(..) | Type::This(_) => {}
                Type::Inter(a, b) => parts.extend([a, b]),
                _ => return None,
            }
        }
        let spelling = format!("{}.{} (which cannot be resolved: {} has no member {})", self.show(prefix), self.name_str(name), self.show(under), self.name_str(name));
        Some(self.types.blocked(&format!("{}: {}", UNRESOLVED_MEMBER, spelling)))
    }

    /// The class of `c`'s declared self type that has the type member `name`, if any.
    pub fn self_type_member_class(&mut self, c: ClassId, name: Name) -> Option<ClassId> {
        let declared = self.syms.class(c).declared_self?;
        let mut parts = vec![declared];
        while let Some(t) = parts.pop() {
            let t = self.deref_alias(t);
            match self.types.get(t) {
                Type::Inter(a, b) => parts.extend([a, b]),
                Type::Class(k, _) if k != c => {
                    self.complete_class(k);
                    if self.syms.class(k).base_types.iter().any(|&(b, _)| self.syms.class(b).type_aliases.contains_key(&name)) {
                        return Some(k);
                    }
                }
                _ => {}
            }
        }
        None
    }

    /// Whether `this` of `c` is a `k` through the self type `c` declares.
    pub(super) fn self_type_derives(&mut self, c: ClassId, k: ClassId) -> bool {
        let Some(declared) = self.syms.class(c).declared_self else { return false };
        let mut parts = vec![declared];
        while let Some(t) = parts.pop() {
            let t = self.deref_alias(t);
            match self.types.get(t) {
                Type::Inter(a, b) => parts.extend([a, b]),
                Type::Class(d, _) => {
                    self.complete_class(d);
                    if self.syms.class(d).base_types.iter().any(|&(b, _)| b == k) {
                        return true;
                    }
                }
                _ => {}
            }
        }
        false
    }

    /// A prefix for a member seen through a value that is no path: the value's type, which
    /// makes the member the projection `T#A`.
    fn projection_prefix(&mut self, t: TypeId) -> TypeId {
        if self.types.is_path(t) {
            return t;
        }
        let t = self.widen_path(t);
        self.widen_lit(t)
    }

    /// The prefix through which the members of `recv`, of type `ty`, are seen: its path when
    /// it is one, its type otherwise.
    pub fn prefix_of(&mut self, recv: crate::tir::TExprId, ty: TypeId) -> TypeId {
        // A receiver typed as a path (`builder.addOne(x)`, of type `builder.type`) is that path.
        if self.types.is_path(ty) {
            return ty;
        }
        // A cast keeps the expression under it, whose path does not have the members; a
        // refinement the expression is typed with fixes members the path leaves abstract (an
        // inline proxy for a `Mirror.ProductOf[T]` bound to the companion object).
        let declared = self.deref(ty);
        let refined = matches!(self.types.get(declared), Type::Refined(..));
        let path = self.path_of(recv).filter(|&p| {
            let under = self.widen_path(p);
            if refined && !self.same_type(under, ty) {
                return false;
            }
            match self.class_of(ty) {
                Some(c) => self.base_type(under, c).is_some(),
                None => true,
            }
        });
        match path {
            Some(p) => p,
            None => self.projection_prefix(ty),
        }
    }

    /// The singleton type of a stable expression: a val, a parameter, an object, `this`, or a
    /// val selected from one of those.
    pub fn path_of(&mut self, te: crate::tir::TExprId) -> Option<TypeId> {
        use crate::tir::TExpr;
        if self.prog.is_cast(te) {
            return None;
        }
        // A given's reference still pending is the call its expansion makes, each a value of its
        // own, no path.
        if matches!(self.prog.expr(te), TExpr::Static(_) | TExpr::Field(..)) && self.is_pending_call(te) {
            return None;
        }
        if let Some(&(recv, s)) = self.folded_paths.get(&te) {
            return self.member_path(recv, s);
        }
        match self.prog.expr(te) {
            TExpr::Local(s) | TExpr::Static(s) => {
                let info = self.syms.sym(s);
                match info.kind {
                    // The local holding an enclosing class's `this` for a lifted class is that
                    // `this` as a path.
                    SymKind::Val if matches!(self.syms.sym(s).sig.as_ref().map(|sig| self.types.get(sig.ret)), Some(Type::This(_))) => {
                        self.syms.sym(s).sig.as_ref().map(|sig| sig.ret)
                    }
                    SymKind::Val | SymKind::Param | SymKind::Given | SymKind::EnumValue(_) if !info.by_name => {
                        Some(self.types.mk(Type::Term(s)))
                    }
                    SymKind::Object(c) => Some(self.types.class(c, &[])),
                    _ => None,
                }
            }
            TExpr::Module(c) => Some(self.types.class(c, &[])),
            TExpr::This | TExpr::Super(_) => {
                let c = match self.inline.args_this {
                    Some(site) => site?,
                    None => self.this_class()?,
                };
                Some(self.this_prefix(c))
            }
            // The enclosing instance of an inner class is its outer class's `this`.
            TExpr::CallMethod(_, s, _) if !self.outer_accessors.is_empty() => {
                let Owner::Class(k) = self.syms.sym(s).owner else { return None };
                if self.outer_accessors.get(&k) != Some(&s) {
                    return None;
                }
                let o = self.enclosing_instance_class(k)?;
                Some(self.this_prefix(o))
            }
            TExpr::Field(recv, s) => self.member_path(recv, s),
            _ => None,
        }
    }

    fn member_path(&mut self, recv: crate::tir::TExprId, s: SymId) -> Option<TypeId> {
        if !matches!(self.syms.sym(s).kind, SymKind::Val | SymKind::Given | SymKind::EnumValue(_)) {
            return None;
        }
        // A member of an object is one value wherever it is reached from; one a class or trait
        // declares, one per object (`object_member_path`).
        if let crate::tir::TExpr::Module(o) = self.prog.expr(recv) {
            return Some(self.object_member_path(o, s));
        }
        let p = self.path_of(recv)?;
        if let Type::Class(o, _) = self.types.get(p) {
            if self.syms.class(o).kind == ClassKind::Object {
                return Some(self.object_member_path(o, s));
            }
        }
        Some(self.types.mk(Type::Select(p, s)))
    }

    /// The path a term reference names when it is stable, with why it is not otherwise.
    pub fn path_of_ref(&mut self, r: super::resolve::TermRef) -> Result<TypeId, &'static str> {
        use super::resolve::TermRef;
        let with_sym = |t: &mut Self, prefix: Option<TypeId>, s: SymId| {
            // Whether a stable def is a path is read off its signature, which is asked for
            // first: a library's or another module's member has none until something asks, and
            // dotty's read of a symbol's info completes it. A stable def is a forwarder, whose
            // signature a source has from its making and a pickle gives with no body typed.
            if matches!(t.syms.sym(s), info if info.kind == SymKind::Def && info.stable) {
                t.sig_of(s);
            }
            let info = t.syms.sym(s);
            match info.kind {
                SymKind::Object(c) => Ok(t.object_ref(c)),
                SymKind::Var => Err("a variable"),
                // A def with only using clauses (`quotes.reflect.Term`) stands for its result,
                // as scalac reads `transparent inline def quotes(using q: Quotes): q.type`.
                SymKind::Def if info.sig.as_ref().map_or(false, |sig| !sig.clauses.is_empty() && sig.clauses.iter().all(|c| c.is_using)) => {
                    let ret = t.sig_of(s).ret;
                    match t.types.get(ret) {
                        Type::Class(..) => Ok(ret),
                        _ => Err("a method"),
                    }
                }
                // An export's forwarder of a stable member is a path as the member is (dotty's
                // `StableRealizable` forwarder `final def v: p.v.type`, `Namer.addForwarder`).
                SymKind::Def if info.stable && info.sig.as_ref().map_or(false, |sig| sig.clauses.is_empty() && sig.tparams.is_empty()) => Ok(match prefix.map(|p| (p, t.types.get(p))) {
                    Some((_, Type::Class(o, _))) if t.syms.class(o).kind == ClassKind::Object => t.object_member_path(o, s),
                    Some((p, _)) => t.types.mk(Type::Select(p, s)),
                    None => t.types.mk(Type::Term(s)),
                }),
                SymKind::Def | SymKind::Overloaded(_) => Err("a method"),
                _ if info.by_name => Err("a by-name parameter"),
                _ => Ok(match prefix.map(|p| (p, t.types.get(p))) {
                    Some((_, Type::Class(o, _))) if t.syms.class(o).kind == ClassKind::Object => t.object_member_path(o, s),
                    Some((p, _)) => t.types.mk(Type::Select(p, s)),
                    None => t.types.mk(Type::Term(s)),
                }),
            }
        };
        let object = |t: &mut Self, c: ClassId| (t.syms.class(c).kind == ClassKind::Object).then(|| t.object_ref(c));
        match r {
            TermRef::Local(s) | TermRef::Global(s) => with_sym(self, None, s),
            TermRef::ModuleMember(c, s) => {
                let p = object(self, c);
                with_sym(self, p, s)
            }
            TermRef::ValueMember(v, m) => {
                let p = self.import_value_prefix(v);
                with_sym(self, Some(p), m)
            }
            TermRef::This(c, s) => {
                if let Some(p) = object(self, c) {
                    return with_sym(self, Some(p), s);
                }
                let p = self.this_prefix(c);
                with_sym(self, Some(p), s)
            }
            TermRef::SelfAlias(c) => {
                self.complete_class(c);
                Ok(self.inline_this_of(c).unwrap_or_else(|| self.this_prefix(c)))
            }
            TermRef::Class(_) | TermRef::ValueClass(..) | TermRef::ModuleClass(..) => Err("a class"),
            TermRef::Package(_) => Err("a package"),
        }
    }

    /// The bounds of a member that a refinement `r` states for the type `t`'s member of its
    /// name: what the refinement asks of `t`.
    /// Whether `t` has the member the refinement `r` of a type over `parent` describes, as dotty's
    /// `TypeComparer.hasMatchingMember` has it.
    pub fn refinement_holds(&mut self, t: TypeId, parent: TypeId, r: RefineId) -> bool {
        match self.types.refinement(r) {
            Refinement::Alias(name, rhs) => match self.member_in_type(t, name, t) {
                Some(MemberInfo::Alias(a)) => self.is_same(a, rhs),
                Some(MemberInfo::Bounds(lo, hi)) if self.same_type(lo, hi) => self.is_same(lo, rhs),
                // The abstract member of a path is the path's own: `v.R` for a `v` whose
                // class declares `type R`.
                Some(MemberInfo::Bounds(..)) if self.types.is_path(t) => {
                    let own = self.types.mk(Type::Member(t, name));
                    self.is_same(own, rhs)
                }
                Some(MemberInfo::Bounds(..)) | None => false,
            },
            Refinement::Bounds(name, lo, hi) => match self.member_in_intersection(t, name) {
                Some(MemberInfo::Alias(a)) => self.is_sub(lo, a) && self.is_sub(a, hi),
                Some(MemberInfo::Bounds(mlo, mhi)) => self.is_sub(lo, mlo) && self.is_sub(mhi, hi),
                None => false,
            },
            wanted_ref @ (Refinement::Term(name, ..) | Refinement::Val(name, ..)) => {
                let wanted = self.refinement_sig(wanted_ref);
                let refined = if self.types.is_path(t) { self.widen_path(t) } else { t };
                let mark = self.snapshot();
                // A recursive refinement of `t`'s type is opened at `t`, as the wanted member was.
                let written = 'member: {
                    let (sig, found, owner_ty, own) = match self.refined_term_through(refined, name, t) {
                        Some(r @ (Refinement::Term(_, s, _) | Refinement::Val(_, s, _))) => (self.refinement_sig(r), s, ANY, true),
                        _ => {
                            let Some((found, owner_ty)) = self.find_member(t, name) else { break 'member false };
                            // An overloaded member holds the refinement when one of its alternatives
                            // qualifies (dotty's `hasMatchingMember`: `hasAltWith(qualifies)`).
                            if let Some(alts) = self.syms.alternatives(found).map(|a| a.to_vec()) {
                                for alt in alts {
                                    let mark = self.snapshot();
                                    let sig = self.refinement_member_sig(alt, t);
                                    if self.term_member_qualifies(wanted_ref, &wanted, sig, alt, owner_ty, name, false, parent) {
                                        break 'member true;
                                    }
                                    self.rollback(&mark);
                                }
                                break 'member false;
                            }
                            (self.refinement_member_sig(found, t), found, owner_ty, false)
                        }
                    };
                    self.term_member_qualifies(wanted_ref, &wanted, sig, found, owner_ty, name, own, parent)
                };
                if written {
                    return true;
                }
                // A type parameter has its bound's members too (`param_bound`): where neither a
                // refinement written on `t` nor a class's member holds, the member a refinement of
                // the bound declares may (the two are one member, met, in dotty's `goAnd` and
                // `goRefined`: what either gives, the meet gives). It is no member of the wanted
                // type's own refinement, so its erased parameters are held to the wanted ones'.
                let bound = self.param_bound(refined);
                if bound == refined {
                    return false;
                }
                self.rollback(&mark);
                match self.refined_term_through(bound, name, t) {
                    Some(r @ (Refinement::Term(_, s, _) | Refinement::Val(_, s, _))) => {
                        // A refinement's `var` stands here as a `val` whose symbol is mutable: the
                        // bound's `var` is no `val`, and its `val` no `var` (a getter and a setter).
                        let mutable = |w: &Self, x: SymId| w.syms.sym(x).mods & crate::ast::mods::MUTABLE != 0;
                        if matches!(wanted_ref, Refinement::Val(_, w, _) if mutable(self, w) != mutable(self, s)) {
                            return false;
                        }
                        let sig = self.refinement_sig(r);
                        let held = self.term_member_qualifies(wanted_ref, &wanted, sig, s, ANY, name, false, parent);
                        if held {
                            HELD_THROUGH_BOUND.with(|n| n.set(n.get() + 1));
                        }
                        held
                    }
                    _ => false,
                }
            }
        }
    }

    /// The type the term members of `t` are looked in where `t` is, or is made of, type
    /// parameters: each parameter in a place a member is read through gives way to its upper
    /// bound, an applied higher-kinded one to its bound applied to its arguments (dotty's
    /// `findMember`: `go(d.info)` of a parameter's `TypeRef`, `go(tp.superType)` of an applied
    /// one, `goParam`); the places are the type itself, the sides of an intersection, a
    /// refinement's parent and an alias's reduct, as `go` reaches a parameter from each. A type
    /// with no parameter in such a place is itself.
    fn param_bound(&mut self, t: TypeId) -> TypeId {
        self.param_bound_past(t, &mut Vec::new())
    }

    /// `param_bound` below the parameters `past` whose bounds the walk is inside: a bound that
    /// comes back to one of them (`T <: U, U <: T`, an error where it is written) is left as
    /// the parameter, so the walk ends.
    fn param_bound_past(&mut self, t: TypeId, past: &mut Vec<TParamId>) -> TypeId {
        let d = self.deref(t);
        match self.types.get(d) {
            Type::Param(p) | Type::AppParam(p, _) if past.contains(&p) => t,
            ty @ (Type::Param(p) | Type::AppParam(p, _)) => {
                let upper = match ty {
                    Type::AppParam(_, args) => self.app_param_upper(p, args),
                    _ => Some(self.syms.tparam(p).upper).filter(|&u| u != ANY),
                };
                let Some(upper) = upper else { return t };
                past.push(p);
                let bound = self.param_bound_past(upper, past);
                past.pop();
                bound
            }
            Type::Inter(x, y) => {
                let (nx, ny) = (self.param_bound_past(x, past), self.param_bound_past(y, past));
                if nx == x && ny == y { t } else { self.types.mk(Type::Inter(nx, ny)) }
            }
            Type::Refined(parent, r) => {
                let np = self.param_bound_past(parent, past);
                if np == parent { t } else { self.types.mk(Type::Refined(np, r)) }
            }
            Type::Alias(..) => match self.reduce_head(d) {
                Some(reduct) => {
                    let bound = self.param_bound_past(reduct, past);
                    if bound == reduct { t } else { bound }
                }
                None => t,
            },
            _ => t,
        }
    }

    /// The signature of the member `found` as `t` has it (`tp1.member(name).info`, seen from
    /// `tp1`).
    fn refinement_member_sig(&mut self, found: SymId, t: TypeId) -> std::sync::Arc<MethodSig> {
        // The member as `t` has it (`tp1.member(name).info`, seen from `tp1`):
        // `k.a.type` for `K`'s `b: a.type` through a `k: K`.
        let own = self.sig_arc(found);
        if self.types.has_paths(own.ret) || own.clauses.iter().any(|c| c.params.iter().any(|p| self.types.has_paths(p.ty))) {
            self.sig_seen_from(own, t, found)
        } else {
            own
        }
    }

    /// `TypeComparer.hasMatchingMember`'s `qualifies` of one member `found` (of the signature
    /// `sig`, seen as `owner_ty`) for the term refinement `wanted_ref` of the signature `wanted`;
    /// `own` where the member is the refinement's own.
    #[allow(clippy::too_many_arguments)]
    fn term_member_qualifies(&mut self, wanted_ref: Refinement, wanted: &MethodSig, sig: std::sync::Arc<MethodSig>, found: SymId, owner_ty: TypeId, name: Name, own: bool, parent: TypeId) -> bool {
        // `qualifies`: a member whose `@targetName` renames it is not the member of its
        // name (a refinement's own members take any target name).
        if !own && self.target_name_of(found).is_some_and(|n| n != name) {
            return false;
        }
        // A `val` refinement asks for a stable member: a `def` or a `var` is none.
        if matches!(wanted_ref, Refinement::Val(..)) && matches!(self.syms.sym(found).kind, SymKind::Def | SymKind::Var) && self.syms.sym(found).sig.as_ref().map_or(true, |sg| sg.clauses.is_empty()) {
            return false;
        }
        let mut subst = self.owner_subst(owner_ty);
        if sig.tparams.len() != wanted.tparams.len() {
            return false;
        }
        // A generic member's type parameters are the wanted one's, whose bounds lie
        // within its own (dotty's `TypeComparer.comparePoly`, `matchingPolyParams`).
        for (&p, &q) in sig.tparams.iter().zip(&wanted.tparams) {
            if p != q {
                let to = self.types.param(q);
                subst.push((p, to));
            }
        }
        for (&p, &q) in sig.tparams.iter().zip(&wanted.tparams) {
            let (lo, hi) = (self.syms.tparam(p).lower, self.syms.tparam(p).upper);
            let (lo, hi) = (self.types.subst(lo, &subst), self.types.subst(hi, &subst));
            let (wlo, whi) = (self.syms.tparam(q).lower, self.syms.tparam(q).upper);
            if !(self.is_sub(lo, wlo) && self.is_sub(whi, hi)) {
                return false;
            }
        }
        let shape = |s: &MethodSig| s.clauses.iter().map(|c| c.params.len()).collect::<Vec<_>>();
        if shape(&sig) != shape(&wanted) {
            return false;
        }
        // The parameters are matched by position, as the override check matches them
        // (`(d: Ctx) => d.T` is `(c: Ctx) => c.T`), and contravariantly (`isSubInfo`'s
        // `matchingMethodParams(.., precise = false)`): `Any => Int` is a `(s: String) =>
        // Int`; a member the refined type's class does not declare is called by
        // reflection, which needs its erased parameters to be the refinement's (`sigsOK`).
        let renamed: Vec<(SymId, TypeId)> = sig
            .clauses
            .iter()
            .zip(&wanted.clauses)
            .flat_map(|(a, b)| a.params.iter().zip(&b.params).map(|(x, y)| (x.sym, y.sym)).collect::<Vec<_>>())
            .filter(|&(x, y)| x != y)
            .map(|(x, y)| (x, self.types.mk(Type::Term(y))))
            .collect();
        for (a, b) in sig.clauses.iter().zip(&wanted.clauses) {
            for (x, y) in a.params.iter().zip(&b.params) {
                // A parameter's mode is part of its type, `=> T` and `T*` in dotty's
                // method types (`TypeComparer.matchingMethodParams`).
                if x.by_name != y.by_name || x.repeated != y.repeated {
                    return false;
                }
                let xt = self.subst_paths(x.ty, &renamed);
                let xt = self.types.subst(xt, &subst);
                if !self.is_sub(y.ty, xt) {
                    return false;
                }
            }
        }
        let ret = self.subst_paths(sig.ret, &renamed);
        let ret = self.types.subst(ret, &subst);
        self.is_sub(ret, wanted.ret) && (own || self.refinement_sigs_ok(parent, name, found, &wanted))
    }

    /// `TypeComparer.hasMatchingMember`'s `sigsOK`: a member `found` that the class of the
    /// refined type (`parent`'s, refinements looked through) does not declare, unless that type
    /// is a `Selectable.WithoutPreciseParameterTypes`, has the erased parameters of the
    /// refinement `wanted` in its own declaration (`Signature.consistentParams` of the symbol's
    /// info); a parameterless member or a generic refinement is compared by type alone.
    fn refinement_sigs_ok(&mut self, parent: TypeId, name: Name, found: SymId, wanted: &MethodSig) -> bool {
        let declared = self.sig_arc(found);
        if wanted.clauses.is_empty() || !wanted.tparams.is_empty() || declared.clauses.is_empty() {
            return true;
        }
        let mut class_part = self.types.refinements_of(parent).0;
        while let Type::Rec(body) = self.types.get(class_part) {
            class_part = self.types.refinements_of(body).0;
        }
        if self.find_member(class_part, name).is_some() {
            return true;
        }
        if let Some(marker) = self.std_selectable_marker() {
            if self.base_type(parent, marker).is_some() {
                return true;
            }
        }
        let terms = |ps: Vec<super::loader::declared::PickledSigParam>| -> Vec<String> {
            ps.into_iter().filter_map(|p| match p {
                super::loader::declared::PickledSigParam::Term(t) => Some(t),
                _ => None,
            }).collect()
        };
        match (self.pickled_signature(found, ""), self.pickled_refinement_signature(wanted, "")) {
            (Some((own, _)), Some((theirs, _))) => terms(own) == terms(theirs),
            // A type whose erasure teq cannot tell is consistent with any (dotty's
            // `tpnme.Uninstantiated`).
            _ => true,
        }
    }

    /// The std's `scala.Selectable.WithoutPreciseParameterTypes`.
    fn std_selectable_marker(&mut self) -> Option<ClassId> {
        let selectable = self.b.selectable?;
        self.complete_class(selectable);
        let companion = self.syms.class(selectable).companion?;
        let name = self.interner.intern("WithoutPreciseParameterTypes");
        self.complete_class(companion);
        self.syms.class(companion).nested.get(&name).copied()
    }

    /// Whether a refinement of the signature `sig` matches `member`, a member of the class seen
    /// as `owner_ty`, which it then refines rather than overloads (dotty's `Denotation.matches`
    /// of a refinement's symbol, `Typer.typedRefinedTypeTree`): as many type parameters, the
    /// same clauses, each parameter of the same mode and type, the member's type parameters and
    /// earlier parameters read as the refinement's. The signatures decide first
    /// (`matchesLoosely`, `Signature.matchDegree`): parameters erased otherwise (a type
    /// parameter's bound that erases otherwise) match nothing, and parameters and result erased
    /// alike match whatever the types; where only the parameters' erasures agree, the infos are
    /// compared (`Type.matches`, `matchingMethodParams`, `refinement_info_matches`).
    pub fn refinement_matches(&mut self, member: SymId, owner_ty: TypeId, sig: &MethodSig) -> bool {
        let theirs = self.sig_arc(member);
        let shape = |s: &MethodSig| s.clauses.iter().map(|c| c.params.len()).collect::<Vec<_>>();
        if theirs.tparams.len() != sig.tparams.len() || shape(&theirs) != shape(sig) {
            return false;
        }
        let subst = self.owner_subst(owner_ty);
        let keys = |ps: &[super::loader::declared::PickledSigParam]| -> Vec<String> {
            ps.iter().map(|p| match p {
                super::loader::declared::PickledSigParam::Types(n) => format!("#{n}"),
                super::loader::declared::PickledSigParam::Term(t) => t.clone(),
            }).collect()
        };
        // The member's signature as the refined type sees it (`asSeenFrom`): a generic member's
        // own type parameters bounded as seen from there too, fresh ones over the substituted
        // bounds (`Parent[c.T]`'s `run[A <: T]` erases `A` as `c.T`).
        let own_sig = if subst.is_empty() || theirs.tparams.is_empty() {
            self.pickled_signature_seen(member, "", &subst)
        } else {
            let fresh: Vec<TParamId> = theirs.tparams.iter().map(|&p| {
                let info = self.syms.tparam(p);
                let (n, variance, arity) = (info.name, info.variance, info.arity);
                let q = self.syms.new_tparam(n, variance);
                self.syms.tparams[q.idx()].arity = arity;
                q
            }).collect();
            let mut seen_subst = subst.clone();
            seen_subst.extend(theirs.tparams.iter().zip(&fresh).map(|(&p, &q)| (p, self.types.param(q))));
            for (&p, &q) in theirs.tparams.iter().zip(&fresh) {
                let (lo, hi) = (self.syms.tparam(p).lower, self.syms.tparam(p).upper);
                self.syms.tparams[q.idx()].lower = self.types.subst(lo, &seen_subst);
                self.syms.tparams[q.idx()].upper = self.types.subst(hi, &seen_subst);
            }
            let mut seen = (*theirs).clone();
            seen.tparams = fresh;
            for p in seen.clauses.iter_mut().flat_map(|c| c.params.iter_mut()) {
                p.ty = self.types.subst(p.ty, &seen_subst);
            }
            seen.ret = self.types.subst(seen.ret, &seen_subst);
            self.pickled_refinement_signature(&seen, "")
        };
        // A type whose erasure teq cannot tell is consistent with any (`tpnme.Uninstantiated`).
        if let (Some((own, own_ret)), Some((refined, refined_ret))) = (own_sig, self.pickled_refinement_signature(sig, "")) {
            if keys(&own) != keys(&refined) {
                return false;
            }
            if own_ret == refined_ret {
                return true;
            }
        }
        self.refinement_info_matches(member, owner_ty, sig)
    }

    /// Whether a refinement of the signature `sig` matches `member` by their infos alone (dotty's
    /// `Type.matches`, which `allOverriddenSymbols` asks through `matchingDecl`): as many type
    /// parameters, their bounds aside, the same clauses, each parameter of the same mode and
    /// type.
    pub fn refinement_info_matches(&mut self, member: SymId, owner_ty: TypeId, sig: &MethodSig) -> bool {
        let theirs = self.sig_arc(member);
        let subst = self.owner_subst(owner_ty);
        self.matching_method_infos(&theirs, sig, subst, false)
    }

    pub(super) fn matching_method_infos(&mut self, theirs: &MethodSig, sig: &MethodSig, mut subst: Subst, loose: bool) -> bool {
        let common = theirs.clauses.len().min(sig.clauses.len());
        if theirs.tparams.len() != sig.tparams.len()
            || theirs.clauses.iter().zip(&sig.clauses).any(|(x, y)| x.params.len() != y.params.len())
            || theirs.clauses[common..].iter().chain(&sig.clauses[common..]).any(|cl| !loose || !cl.params.is_empty())
        {
            return false;
        }
        for (&p, &q) in theirs.tparams.iter().zip(&sig.tparams) {
            if p != q {
                let to = self.types.param(q);
                subst.push((p, to));
            }
        }
        let pairs: Vec<(ParamSig, ParamSig)> = theirs.clauses.iter().flat_map(|c| c.params.iter().cloned()).zip(sig.clauses.iter().flat_map(|c| c.params.iter().cloned())).collect();
        let renamed: Vec<(SymId, TypeId)> = pairs.iter().filter(|(p, q)| p.sym != q.sym).map(|(p, q)| (p.sym, self.types.mk(Type::Term(q.sym)))).collect();
        let mark = self.snapshot();
        for (p, q) in &pairs {
            if p.by_name != q.by_name || p.repeated != q.repeated {
                self.rollback(&mark);
                return false;
            }
            let t = self.subst_paths(p.ty, &renamed);
            let t = self.types.subst(t, &subst);
            if !self.is_same(t, q.ty) {
                self.rollback(&mark);
                return false;
            }
        }
        true
    }

    /// Whether the refinement's signature `sig` conforms to the member's `theirs` (seen from the
    /// receiver, its owner's parameters bound by `owner_ty`), as dotty's `TypeComparer` compares
    /// two method types (`compareMethod`, `comparePoly`): the same type parameters with the same
    /// bounds, the same parameters, and a result below the member's.
    pub fn refined_info_conforms(&mut self, theirs: &MethodSig, owner_ty: TypeId, sig: &MethodSig) -> bool {
        let shape = |s: &MethodSig| s.clauses.iter().map(|c| (c.params.len(), c.is_using)).collect::<Vec<_>>();
        if theirs.tparams.len() != sig.tparams.len() || shape(theirs) != shape(sig) {
            return false;
        }
        let mut subst = self.owner_subst(owner_ty);
        for (&p, &q) in theirs.tparams.iter().zip(&sig.tparams) {
            if p != q {
                let to = self.types.param(q);
                subst.push((p, to));
            }
        }
        let pairs: Vec<(ParamSig, ParamSig)> = theirs.clauses.iter().flat_map(|c| c.params.iter().cloned()).zip(sig.clauses.iter().flat_map(|c| c.params.iter().cloned())).collect();
        let renamed: Vec<(SymId, TypeId)> = pairs.iter().filter(|(p, q)| p.sym != q.sym).map(|(p, q)| (p.sym, self.types.mk(Type::Term(q.sym)))).collect();
        let mark = self.snapshot();
        let seen = |w: &mut Self, t: TypeId| {
            let t = w.subst_paths(t, &renamed);
            w.types.subst(t, &subst)
        };
        // `matchingPolyParams`: the member's bounds lie within the refinement's, contravariantly.
        for (&p, &q) in theirs.tparams.iter().zip(&sig.tparams) {
            let (lo, hi) = (self.syms.tparam(p).lower, self.syms.tparam(p).upper);
            let (lo, hi) = (seen(self, lo), seen(self, hi));
            let (qlo, qhi) = (self.syms.tparam(q).lower, self.syms.tparam(q).upper);
            if !self.is_sub(qlo, lo) || !self.is_sub(hi, qhi) {
                self.rollback(&mark);
                return false;
            }
        }
        for (p, q) in &pairs {
            let t = seen(self, p.ty);
            if p.by_name != q.by_name || p.repeated != q.repeated || !self.is_same(t, q.ty) {
                self.rollback(&mark);
                return false;
            }
        }
        let ret = seen(self, theirs.ret);
        if !self.is_sub(sig.ret, ret) {
            self.rollback(&mark);
            return false;
        }
        true
    }

    /// The member `name` of `t`, where an intersection's parts declare it as an alias and as
    /// bounds the alias does not meet: the two infos intersected, `>: x | lo <: x & hi`, as
    /// scalac's `&` of a `TypeAlias` and `TypeBounds` (`ProductOf[B] { type MirroredElemTypes
    /// = t } & Mirror.Of[B]` has `t & Tuple`).
    fn member_in_intersection(&mut self, t: TypeId, name: Name) -> Option<MemberInfo> {
        let d = self.dealias(t);
        let Type::Inter(a, b) = self.types.get(d) else { return self.member_in_type(t, name, t) };
        let (ma, mb) = (self.member_in_type(a, name, t), self.member_in_type(b, name, t));
        match (ma, mb) {
            (Some(MemberInfo::Bounds(lo, hi)), other) | (other @ Some(MemberInfo::Alias(_)), Some(MemberInfo::Bounds(lo, hi))) => Some(self.bounds_meet(lo, hi, other)),
            (Some(m), _) => Some(m),
            (None, m) => m,
        }
    }

    /// The structural member `name` of a refined type, with the refinement chain it sits in.
    pub fn refined_term(&mut self, t: TypeId, name: Name) -> Option<Refinement> {
        let t = self.deref(t);
        self.refined_term_through(t, name, t)
    }

    /// The structural member `name` of the refined type `t` selected through `prefix`, the
    /// receiver's path or `t`: a recursive refinement is opened at it (`goRec`). Refinements
    /// that make an overload give none (`refined_alternatives` keeps them).
    pub fn refined_term_through(&mut self, t: TypeId, name: Name, prefix: TypeId) -> Option<Refinement> {
        self.refined_alternatives(t, name, prefix).ok().flatten()
    }

    /// `refined_term_through` as a denotation: the refinement, none, or `Err` with the
    /// alternatives where the parts' refinements make an overload, in the order the meet makes
    /// them, the rightmost part's last. An overload stays one whatever another part refines
    /// (`MultiDenotation.meet`: `R["k"] & R["v"] & R["z"]`'s three `get`s).
    pub fn refined_alternatives(&mut self, t: TypeId, name: Name, prefix: TypeId) -> Result<Option<Refinement>, Vec<Refinement>> {
        self.refined_alternatives_at(t, name, &mut RecPrefix::Known(prefix))
    }

    /// `refined_alternatives` of a receiver's type `t` selected on the receiver `recv`, whose
    /// path is the prefix a recursive refinement is opened at, `fallback` where it is none. The
    /// path is taken only where a recursive refinement is met: dotty's `findMember` uses the
    /// prefix in `goRec` alone (`substRecThis(rt, pre)`).
    pub fn refined_alternatives_on(&mut self, t: TypeId, name: Name, recv: crate::tir::TExprId, fallback: TypeId) -> Result<Option<Refinement>, Vec<Refinement>> {
        self.refined_alternatives_at(t, name, &mut RecPrefix::Of(recv, fallback))
    }

    fn refined_alternatives_at(&mut self, t: TypeId, name: Name, prefix: &mut RecPrefix) -> Result<Option<Refinement>, Vec<Refinement>> {
        let mut t = self.deref(t);
        loop {
            match self.types.get(t) {
                Type::Rec(body) => {
                    let p = match *prefix {
                        RecPrefix::Known(p) => p,
                        RecPrefix::Of(recv, fallback) => {
                            let p = self.path_of(recv).unwrap_or(fallback);
                            *prefix = RecPrefix::Known(p);
                            p
                        }
                    };
                    t = self.opened_rec(body, p)
                }
                // `goAnd`: the two sides' denotations met (`Denotation.meet`): one side's where
                // the other refines no member of the name, two vals' types intersected, two
                // methods' infos met (`infoMeet`); two methods whose infos do not meet are an
                // overload, which no refinement narrows (`Overloaded definitions introduced by
                // refinements cannot be resolved`).
                Type::Inter(a, b) => {
                    let (x, y) = (self.refined_alternatives_at(a, name, prefix), self.refined_alternatives_at(b, name, prefix));
                    let (x, y) = match (x, y) {
                        (Err(mut xs), Err(ys)) => {
                            xs.extend(ys);
                            return Err(xs);
                        }
                        (Err(mut xs), Ok(y)) => {
                            xs.extend(y);
                            return Err(xs);
                        }
                        (Ok(x), Err(ys)) => return Err(x.into_iter().chain(ys).collect()),
                        (Ok(x), Ok(y)) => (x, y),
                    };
                    return match (x, y) {
                        (None, None) => Ok(None),
                        (Some(x), None) | (None, Some(x)) => Ok(Some(x)),
                        (Some(x), Some(y)) if x == y => Ok(Some(x)),
                        (Some(Refinement::Val(n, s, tx)), Some(Refinement::Val(_, _, ty))) => Ok(Some(Refinement::Val(n, s, if tx == ty { tx } else { self.types.inter(tx, ty) }))),
                        // Two refinements of one signature, declared apart, join (`infoMeet`): the
                        // first's parameters, the second's type parameters read as the first's and
                        // the bounds met, the results intersected.
                        (Some(x @ Refinement::Term(n, s, _)), Some(y @ Refinement::Term(..))) => {
                            let (xs, ys) = (self.refinement_sig(x), self.refinement_sig(y));
                            let declared = self.sig_arc(s).tparams.clone();
                            match self.meet_method_infos(&xs, &ys, &declared) {
                                Some((bounds, params, ret)) => {
                                    let items: Vec<TypeId> = bounds.into_iter().chain(params).chain([ret]).collect();
                                    Ok(Some(Refinement::Term(n, s, self.types.list(&items))))
                                }
                                None => Err(vec![x, y]),
                            }
                        }
                        (Some(x), Some(y)) => Err(vec![x, y]),
                    };
                }
                Type::Refined(p, r) => {
                    let refinement = self.types.refinement(r);
                    if matches!(refinement, Refinement::Term(n, ..) | Refinement::Val(n, ..) if n == name) {
                        return Ok(Some(refinement));
                    }
                    t = p;
                }
                Type::Alias(..) => match self.reduce_head(t) {
                    Some(r) => t = r,
                    None => return Ok(None),
                },
                _ => return Ok(None),
            }
        }
    }

    /// dotty's `infoMeet` of two method infos `xs` and `ys`, over the type parameters `onto`
    /// (as many as each has; `xs`'s and `ys`'s read as them, `tp2.resType.subst(tp2, tp1)`): the
    /// bounds met (`paramInfos.zipWithConserve(_ & _)`), each a lower and an upper, then the
    /// parameter types, which have to be the same (`matchingMethodParams`), `ys`'s parameters
    /// read as `xs`'s, then the results intersected. None where they do not meet (`NoType`): a
    /// different number of type parameters or another shape or parameter.
    pub fn meet_method_infos(&mut self, xs: &MethodSig, ys: &MethodSig, onto: &[TParamId]) -> Option<(Vec<TypeId>, Vec<TypeId>, TypeId)> {
        let shape = |s: &MethodSig| s.clauses.iter().map(|c| (c.params.len(), c.is_using)).collect::<Vec<_>>();
        if xs.tparams.len() != ys.tparams.len() || xs.tparams.len() != onto.len() || shape(xs) != shape(ys) {
            return None;
        }
        let to = |w: &Self, from: &[TParamId]| -> Subst { from.iter().zip(onto).filter(|(p, q)| p != q).map(|(&p, &q)| (p, w.types.param(q))).collect() };
        let (sx, sy) = (to(self, &xs.tparams), to(self, &ys.tparams));
        let renamed: Vec<(SymId, TypeId)> = ys.clauses.iter().flat_map(|c| c.params.iter()).zip(xs.clauses.iter().flat_map(|c| c.params.iter())).filter(|(q, p)| q.sym != p.sym).map(|(q, p)| (q.sym, self.types.mk(Type::Term(p.sym)))).collect();
        let mut bounds = Vec::with_capacity(2 * onto.len());
        for (&p, &q) in xs.tparams.iter().zip(&ys.tparams) {
            let (xl, xh) = (self.syms.tparam(p).lower, self.syms.tparam(p).upper);
            let (yl, yh) = (self.syms.tparam(q).lower, self.syms.tparam(q).upper);
            let (xl, xh) = (self.types.subst(xl, &sx), self.types.subst(xh, &sx));
            let (yl, yh) = (self.types.subst(yl, &sy), self.types.subst(yh, &sy));
            bounds.push(if xl == yl { xl } else { self.types.union(xl, yl) });
            bounds.push(if xh == yh { xh } else { self.types.inter(xh, yh) });
        }
        let mark = self.snapshot();
        let mut params = Vec::new();
        for (p, q) in xs.clauses.iter().flat_map(|c| c.params.iter()).zip(ys.clauses.iter().flat_map(|c| c.params.iter())) {
            let pt = self.types.subst(p.ty, &sx);
            let qt = self.subst_paths(q.ty, &renamed);
            let qt = self.types.subst(qt, &sy);
            if p.by_name != q.by_name || p.repeated != q.repeated || !self.is_same(pt, qt) {
                self.rollback(&mark);
                return None;
            }
            params.push(pt);
        }
        let xret = self.types.subst(xs.ret, &sx);
        let yret = self.subst_paths(ys.ret, &renamed);
        let yret = self.types.subst(yret, &sy);
        let ret = if xret == yret { xret } else { self.types.inter(xret, yret) };
        Some((bounds, params, ret))
    }
}

/// The prefix a recursive refinement is opened at: known, or the path of a receiver taken when
/// one is met (`refined_alternatives_on`).
#[derive(Clone, Copy)]
enum RecPrefix {
    Known(TypeId),
    Of(crate::tir::TExprId, TypeId),
}

struct Rebase<'r> {
    this_of: Option<(ClassId, TypeId)>,
    terms: &'r [(SymId, TypeId)],
    /// A member seen through a term replaced by a variable becomes a variable of its own.
    approx: bool,
    /// The type is a member's own declaration: only the class's own `this` moves, since an
    /// ancestor's `C.this` written in it names an enclosing instance (an anonymous `Validate`
    /// inside `Validate.contramap` with `type R = self.R`).
    own: bool,
    /// A type member selected on a path that moves stays a selection on the new path
    /// (`Boxes.ib.T`), as dotty's substitution of a parameter keeps the `TypeRef`
    /// (`derivedSelect`), rather than the member's type there.
    keep: bool,
}

/// The inherited type members (`Worker::inherited_type_member`) and nested classes
/// (`Worker::inherited_nested_class`) a class was searched for by name, the misses too, as dotty's
/// `SymDenotations.membersNamed` caches a class's members by name, and the names its bases declare a
/// nested class or a type alias of, as dotty's `memberNames` keeps them: a name none declares is a
/// miss without a search. Each is of the tables as they were at its stamp, read again for a name
/// written since (`symbols::type_member_written_since`), and all are dropped where every class's may
/// have changed (`symbols::TYPE_MEMBERS_GENERATION`, a retype).
#[derive(Default)]
pub struct InheritedNamed {
    generation: u64,
    pub types: FxMap<(ClassId, Name), (u64, Option<super::resolve::TypeRef>)>,
    pub nested: FxMap<(ClassId, Name), (u64, Option<ClassId>)>,
    /// By class: the stamp, the number of the class's bases then (a class completed since has
    /// more) and the names.
    pub names: FxMap<ClassId, (u64, usize, FxMap<Name, ()>)>,
}

impl InheritedNamed {
    /// Drops what was found before every class's members may have changed.
    #[inline]
    pub fn current(&mut self) {
        let now = crate::symbols::TYPE_MEMBERS_GENERATION.load(std::sync::atomic::Ordering::Relaxed);
        if now != self.generation {
            self.types.clear();
            self.nested.clear();
            self.names.clear();
            self.generation = now;
        }
    }
}

#[cfg(test)]
mod param_bound_tests {
    use super::*;

    const PROGRAM: &str = "trait Named\nobject O:\n  type Id[A] = A\n  type Selfish = AnyRef { def self: Int }\n@main def run(): Unit = println(1)\n";

    fn alias(w: &mut Worker, n: &str) -> AliasId {
        let n = w.interner.intern(n);
        let a = (0..w.syms.aliases.len()).map(|i| AliasId(i as u32)).find(|&a| w.syms.aliases[a.idx()].name == n).expect("the alias");
        w.complete_alias(a);
        a
    }

    fn param(w: &mut Worker, n: &str, upper: TypeId) -> (TParamId, TypeId) {
        let p = w.syms.new_tparam(w.interner.intern(n), 0);
        w.syms.tparams[p.idx()].upper = upper;
        (p, w.types.param(p))
    }

    /// The type a parameter's term members are looked in: its bound, through as many parameters
    /// as the bounds name, the sides of an intersection, a refinement's parent and an alias's
    /// reduct; a type with no parameter in such a place is itself; and two parameters bounded by
    /// each other (`T <: U, U <: T`), alone and inside an intersection, end the walk at the
    /// parameter it came back to.
    #[test]
    fn a_parameter_gives_way_to_its_bound_and_a_cycle_ends() {
        crate::with_typed_program("param-bound", PROGRAM, &[], |w| {
            let selfish = alias(w, "Selfish");
            let refined = w.syms.aliases[selfish.idx()].rhs;
            assert!(matches!(w.types.get(refined), Type::Refined(..)));
            let named = (0..w.syms.classes.len()).map(|i| ClassId(i as u32)).find(|&c| w.interner.get(w.syms.class(c).name) == "Named").expect("the trait");
            let named = w.types.class(named, &[]);
            // `T <: AnyRef { def self: Int }`, `U <: T`, `V <: U`: each is the refinement.
            let (_, t) = param(w, "T", refined);
            let (_, u) = param(w, "U", t);
            let (_, v) = param(w, "V", u);
            assert_eq!(w.param_bound(t), refined);
            assert_eq!(w.param_bound(v), refined);
            // No bound, and no parameter: themselves.
            let (_, free) = param(w, "Free", ANY);
            assert_eq!(w.param_bound(free), free);
            assert_eq!(w.param_bound(refined), refined);
            let plain = w.types.mk(Type::Inter(refined, named));
            assert_eq!(w.param_bound(plain), plain);
            // `T & Named` and `W <: T & Named`: the refinement in the parameter's place.
            let both = w.types.mk(Type::Inter(t, named));
            assert_eq!(w.param_bound(both), plain);
            let (_, w1) = param(w, "W", both);
            assert_eq!(w.param_bound(w1), plain);
            // A refinement over the parameter: over its bound.
            let Type::Refined(_, r) = w.types.get(refined) else { panic!("a refinement") };
            let over = w.types.mk(Type::Refined(t, r));
            assert_eq!(w.param_bound(over), w.types.mk(Type::Refined(refined, r)));
            // `Id[T]`: the alias's reduct followed; `Id[Named]` is itself.
            let id = alias(w, "Id");
            let through = w.types.mk(Type::Alias(id, w.types.list(&[t])));
            assert_eq!(w.param_bound(through), refined);
            let kept = w.types.mk(Type::Alias(id, w.types.list(&[named])));
            assert_eq!(w.param_bound(kept), kept);
            // `A <: B, B <: A`: the walk ends at the parameter it came back to, from either.
            let (a, at) = param(w, "A", ANY);
            let (_, bt) = param(w, "B", at);
            w.syms.tparams[a.idx()].upper = bt;
            assert_eq!(w.param_bound(at), at);
            assert_eq!(w.param_bound(bt), bt);
            // A parameter bounded by itself, and the cycle inside an intersection beside a bound that ends.
            let (c, ct) = param(w, "C", ANY);
            w.syms.tparams[c.idx()].upper = ct;
            assert_eq!(w.param_bound(ct), ct);
            let (d, dt) = param(w, "D", ANY);
            let beside = w.types.mk(Type::Inter(dt, t));
            let (_, et) = param(w, "E", beside);
            w.syms.tparams[d.idx()].upper = et;
            assert_eq!(w.param_bound(dt), w.types.mk(Type::Inter(dt, refined)));
        });
    }
}
