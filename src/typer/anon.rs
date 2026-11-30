//! Anonymous classes. `new T { ... }` becomes a final class of its own, created where the
//! expression stands and typed in the environment of that place. What its members use from there
//! (locals, using evidence, the `this` of enclosing classes) is passed to the constructor, so the
//! class itself can be emitted at the top level like any other.

use super::{Env, Frame, Worker};
use crate::ast::{self, mods, DefId, DefKind, TyExpr};
use crate::source::{FileId, Span};
use crate::symbols::*;
use crate::tir::*;
use crate::types::*;
use std::sync::Arc;

impl<'a> Worker<'a> {
    /// Whether a parent's type as written leaves type parameters to infer, which is where the reference types
    /// the parent's constructor call ahead of the super call (`Namer.parentType`: `ptype.typeParams` is not
    /// empty): a generic class or a generic alias named without its type arguments; not an alias of an applied
    /// type (`type VS = V[String]`), whose arguments are the alias's.
    fn parent_targs_left(&mut self, ty: ast::TyExprId) -> bool {
        match self.cur_ast().ty(ty) {
            TyExpr::Apply(..) => false,
            TyExpr::Resolved(t) => matches!(self.types.get(t), Type::Ctor(k) if !self.syms.class(k).tparams.is_empty()),
            // An annotation leaves the type it is written on what it is (`G[T] @uncheckedVariance`).
            TyExpr::Unchecked(inner) | TyExpr::UncheckedVariance(inner) | TyExpr::Annotated(inner, ..) => self.parent_targs_left(inner),
            // A name or a path: the constructor it names, nothing of the place's own types read.
            TyExpr::Name(_) | TyExpr::Select(..) => {
                let t = self.resolve_type_ctor(ty);
                match self.types.get(t) {
                    Type::Ctor(k) => !self.syms.class(k).tparams.is_empty(),
                    Type::Lambda(..) => true,
                    _ => false,
                }
            }
            _ => false,
        }
    }

    /// Whether the reference types the parent call of a clause whose type is written `ty` AHEAD of the class's
    /// parents, the one test of every place that asks (an anonymous class's creation, a class's, object's or
    /// trait's parent call, the signature help): the type as written leaves type parameters to infer, with or
    /// without an argument list (`Namer.parentType`: a parent written as a type gets a synthetic application,
    /// `typedParentType`). `bare_new`: the clause is the bare name of an anonymous class's parent, no argument
    /// list written, of the class and under the expected type given: `Typer.typedNew` infers such a parent's type
    /// parameters from the expected type first (`inferTypeParams`), and where that fixes them all there is
    /// nothing left to type ahead.
    pub(super) fn parent_typed_ahead(&mut self, ty: ast::TyExprId, bare_new: Option<(ClassId, Option<TypeId>)>) -> bool {
        if !self.parent_targs_left(ty) {
            return false;
        }
        match bare_new {
            Some((k, expected)) => !self.expected_gives_parent_targs(k, expected),
            None => true,
        }
    }

    /// Whether the expected type fixes every type parameter of the class `k` named bare as an anonymous class's
    /// parent, as `Inferencing.inferTypeParams` asks it (`k[vars] <:< pt`, then fully defined with no variable left
    /// at its bottom): the expected type is the class applied, or a base class of it applied, each parameter of
    /// `k` stands as an argument there, and the expected argument at that place constrains it: an open variable
    /// only where it has a bound of its own; under an invariant parameter a type, or a wildcard with a bound that
    /// says something; under
    /// a covariant one anything but `Any` (an upper bound of `Any` leaves the variable at `Nothing`); under a
    /// contravariant one anything (the variable goes up). `Any` and `AnyRef` fix none.
    fn expected_gives_parent_targs(&mut self, k: ClassId, expected: Option<TypeId>) -> bool {
        let Some(t) = self.concrete_expected(expected).map(|t| self.dealias(t)) else { return false };
        // What is solved so far, nothing forced: a variable still open in the expected type is the question.
        let t = self.zonk(t);
        let Type::Class(ec, eargs) = self.types.get(self.types.strip_nested(t)) else { return false };
        let eargs = self.types.items(eargs).to_vec();
        let tparams = self.syms.class(k).tparams.clone();
        // `k` as the expected class sees it: the class itself over its own parameters, or its base type.
        let Some(&(_, seen)) = self.syms.class(k).base_types.iter().find(|&&(b, _)| b == ec) else { return false };
        let Type::Class(_, sargs) = self.types.get(self.types.strip_nested(seen)) else { return false };
        let sargs = self.types.items(sargs).to_vec();
        self.unmade_read(ec, eargs.len());
        let variances: Vec<i8> = self.syms.class(ec).tparams.iter().map(|&p| self.syms.tparam(p).variance).collect();
        if tparams.is_empty() || sargs.len() != eargs.len() {
            return false;
        }
        tparams.iter().all(|&p| {
            let param = self.types.param(p);
            sargs.iter().zip(&eargs).zip(&variances).any(|((&sa, &ea), &v)| sa == param && self.argument_fixes(ea, v))
        })
    }

    /// Whether the expected type argument `ea`, under a parameter of variance `v`, constrains the variable that
    /// stands there (`expected_gives_parent_targs`).
    fn argument_fixes(&mut self, ea: TypeId, v: i8) -> bool {
        // An open variable (the type parameter of a method being applied) fixes the parameter where an argument
        // typed before gave it a lower bound (`gen(1, new C {})`); the bound it was declared with says nothing
        // (`def gen[A <: AnyRef](c: C[A])`: the reference leaves it at its bottom), nor does a variable inside
        // the argument.
        if let Type::Var(open) = self.types.get(ea) {
            return self.bounds_through_vars(open, false).iter().any(|&b| b != NOTHING);
        }
        if self.types.has_vars(ea) {
            return false;
        }
        match (self.types.get(ea), v) {
            (_, v) if v < 0 => true,
            (Type::Wild, _) => false,
            (Type::BoundedWild(lo, hi), 0) => lo != NOTHING || hi != ANY,
            (Type::BoundedWild(_, hi), _) => hi != ANY,
            (_, 0) => true,
            _ => ea != ANY,
        }
    }

    /// What a class asks of the class it extends, asked where an anonymous class of an empty body is made as its
    /// parent's creation and no class is (`type_new_anon`): `k` is not final, a value class among the final ones
    /// (`Namer.checkedParentType`'s `ExtendFinalClass`), nor sealed in another source file
    /// (`UnableToExtendSealedClass`); by the tests and the words a class with a body is held to (`set_parents`),
    /// the class described as the reference describes an anonymous one. Both are told at the creation, the
    /// class's own position for the reference (`cls.srcPos`), as the typer's records they are; a class with a body
    /// is told of a sealed parent at the parent's name still (`set_parents`). A class of the lean std
    /// (`std_source`: not a jar's) is asked nothing here: what it declares final, sealed or of a self type is the
    /// std's own shape and not always its library's (`ArrayBuffer` is final there and open in the library), and
    /// its creation with an empty body stays what it was.
    fn check_anon_parent(&mut self, k: ClassId, span: Span) {
        if self.site_is_typed_body() || self.std_source(self.syms.class(k).file) {
            return;
        }
        if self.final_for_subclasses(k) {
            let msg = format!("anonymous class {{...}} cannot extend final {}", self.class_description(k));
            self.error_by(crate::source::Group::Typer, span, msg);
        } else if self.sealed_in_another_source(k) {
            let msg = self.sealed_elsewhere_msg(k);
            self.error_by(crate::source::Group::Typer, span, msg);
        }
    }

    /// scalac's E058 for an anonymous class of an empty body made as the creation of `k`, whose type the creation
    /// has (`this_ty`): what `this` is in that class, the parent's instance and nothing more, has to conform to the
    /// self type `k` and each of its bases declare, under the creation's type arguments (`check_self_types`, the
    /// class's own check). A self type that names a path (an enclosing class's member) is left as it was: seen
    /// from a class that is not made, it has no prefix to be read through.
    fn check_anon_self_type(&mut self, k: ClassId, this_ty: TypeId, span: Span) {
        if this_ty == ERROR || self.site_is_typed_body() || self.std_source(self.syms.class(k).file) {
            return;
        }
        if !self.syms.class(k).base_types.iter().any(|&(b, _)| self.syms.class(b).declared_self.is_some()) {
            return;
        }
        let this_ty = self.solve_in(this_ty);
        let this_class = self.types.strip_nested(this_ty);
        let Type::Class(tk, targs) = self.types.get(this_class) else { return };
        if tk != k {
            return;
        }
        let subst: Subst = self.syms.class(k).tparams.iter().copied().zip(self.types.items(targs).iter().copied()).collect();
        let bases: Vec<(ClassId, TypeId)> = self.syms.class(k).base_types.clone();
        for (b, bt) in bases {
            let Some(declared) = self.syms.class(b).declared_self else { continue };
            let seen = if subst.is_empty() { bt } else { self.types.subst(bt, &subst) };
            let through = self.owner_subst(seen);
            let required = self.types.subst(declared, &through);
            if self.types.has_paths(required) {
                continue;
            }
            let mark = self.snapshot();
            let ok = self.is_sub(this_ty, required);
            self.rollback(&mark);
            if !ok {
                let described = format!("{} {{...}}", self.show(this_ty));
                let owner = format!("anonymous class {}", described);
                self.self_type_refused(&described, &owner, required, b, span, true);
                return;
            }
        }
    }

    pub fn type_new_anon(&mut self, d: DefId, span: Span, expected: Option<TypeId>) -> (TExprId, TypeId) {
        let file = self.env.file;
        let ast = self.cur_ast();
        let DefKind::Class(cls) = &ast.def(d).kind else { unreachable!() };
        // A class the body under the definition check makes is the stored body's own, which
        // each expansion copies (`InlineDefinition::classes`).
        let stored = self.stores_classes();
        if self.checks_inline_definition() && !stored {
            self.note_held(HeldForm::LocalClass);
            return (self.prog.add(TExpr::Unit), expected.unwrap_or(ERROR));
        }
        // An anonymous class in an inline body is a class of its own at each expansion, as
        // scalac duplicates it, since its members are typed under the expansion's arguments.
        let inlined = self.inline.depth > 0 || stored;
        if !inlined {
            if let Some(&c) = self.def_classes.get(file.0 as usize, &d) {
                return self.anon_instance(c);
            }
        }
        if cls.parents.is_empty() {
            return self.type_parentless_anon(d, cls, span, expected, inlined, stored);
        }
        let first = &cls.parents[0];
        let class_parent = match self.plain_class_parent(first.ty) {
            Err(()) => return (self.prog.add(TExpr::Unit), ERROR),
            Ok(Some(k))
                if cls.parents.len() == 1
                    && cls.body.is_empty()
                    && self.syms.class(k).mods & mods::ABSTRACT == 0
                    && !self.guarded_super_ctor(k, first.args.iter().all(|(l, _)| l.is_empty())) =>
            {
                let first_written = matches!(first.args.as_slice(), [(_, false), _, ..]);
                let args: Vec<(ast::ListRef, bool, Span, super::apply::FunEnd)> =
                    first.args.iter().enumerate().map(|(k, &(l, using))| (l, using, span, super::apply::FunEnd::at(first.fun_end(ast, k)))).collect();
                let told = self.diags.items.len();
                // The creation is this class's parent call: a super call for its constructors' access
                // (`Worker::construct` knows it by the span), unless the reference types it ahead to infer the
                // parent's type arguments (`parent_typed_ahead`): a generic parent written without its type
                // arguments, which the expected type fixes for a bare name alone.
                let ahead = self.parent_typed_ahead(first.ty, first.args.is_empty().then_some((k, expected)));
                self.anon_super_call = Some((span, ahead));
                let outer = self.in_place_parent_of.replace((None, k));
                let typed = self.type_new(first.ty, &args, first_written, span, expected);
                self.in_place_parent_of = outer;
                self.anon_super_call = None;
                // No class is made, and the creation is still the subclass it stands for: what a class asks of its
                // parent is asked of it (`check_anon_parent`, `check_anon_self_type`), where the creation itself
                // stands: one the place may not make is told of that alone, as the reference tells it.
                if !self.diags.items.iter().skip(told).any(|d| !d.is_warning) {
                    self.check_anon_parent(k, span);
                    self.check_anon_self_type(k, typed.1, span);
                }
                // The arguments are the anonymous class's parent call, which dotty keeps in the class's definition,
                // though teq makes no class here: its creation is marked as that call, where the walk of the
                // constructor's code stops (`MARK_ANON_PARENT`), the block of the temporaries its arguments are
                // evaluated into with it.
                let mut at = typed.0;
                loop {
                    match self.prog.expr(at) {
                        TExpr::New(..) => {
                            *self.expr_marks.entry(at).or_default() |= super::MARK_ANON_PARENT;
                            break;
                        }
                        TExpr::Block(_, res) => {
                            *self.expr_marks.entry(at).or_default() |= super::MARK_ANON_PARENT;
                            at = res;
                        }
                        _ => break,
                    }
                }
                return typed;
            }
            Ok(k) => k,
        };
        if self.js_trait_parent(first.ty) {
            return self.type_js_object(cls, span, expected);
        }
        let name = match self.product_class_name(file, d) {
            Some(n) => n,
            None => self.class_name_at(span, stored),
        };
        let c = self.syms.new_class(name, ClassKind::Anon, mods::FINAL, Owner::Local, file, Some(d), span);
        self.record_self_alias(c);
        self.note_made_at(c, span, stored);
        if !inlined {
            self.def_classes.insert(file.0 as usize, d, c);
            if self.made_watch {
                self.made_local.push(super::Made { file, anon: Some(d), class: c, drop: 0 });
            }
        }
        self.set_anon_env(c, Arc::new(self.env.clone()));
        self.enter_body(file, c, &cls.body);
        self.syms.class_mut(c).state().set(Completion::InProgress);
        let mut parents = Vec::with_capacity(cls.parents.len());
        // The arguments of the superclass are evaluated here, where the class is created, and
        // fix its type arguments when the parent clause leaves them out.
        let mut parent_args = None;
        // The clause of a first parent typed ahead and refused for its constructors, here where the class is made:
        // an error's type for the reference, of which nothing more is asked (`set_parents_of`).
        let mut refused_ahead = None;
        for (i, p) in cls.parents.iter().enumerate() {
            let written = match ast.ty(p.ty) {
                TyExpr::Apply(..) => true,
                TyExpr::Resolved(t) => !matches!(self.types.get(t), Type::Ctor(_)),
                _ => false,
            };
            if let (0, Some(k)) = (i, class_parent) {
                if self.parent_typed_ahead(p.ty, None) && self.ctor_call_refused(k, super::apply::CtorCall::Ahead(None)) {
                    refused_ahead = Some(ast.ty_spans[p.ty.idx()]);
                }
            }
            let infers = i == 0 && !p.args.is_empty() && !written && class_parent.map_or(false, |k| !self.syms.class(k).tparams.is_empty());
            let t = if infers {
                // `new C(args) { ... }` where a `C[X, Y]` is expected: the expected type fixes
                // the arguments, as scalac infers them from the args and the expected type.
                let from_expected = expected.and_then(|e| {
                    let d = self.dealias(e);
                    matches!(self.types.get(d), Type::Class(k, _) if Some(k) == class_parent).then_some(d)
                });
                let ahead = self.parent_typed_ahead(p.ty, None);
                let typed = self.type_parent_ctor_at(c, Some(p), class_parent.unwrap(), from_expected, true, Some(ahead));
                parent_args = typed.map(|(call, _)| call);
                typed.map_or(ERROR, |(_, ty)| ty)
            } else {
                let r = self.resolve_anon_parent(p.ty, expected);
                r
            };
            parents.push((t, ast.ty_spans[p.ty.idx()]));
        }
        let first_parent_ty = parents[0].0;
        self.set_parents_of(c, parents, refused_ahead);
        self.syms.class_mut(c).state().set(Completion::Done);
        // Its export clauses, completed where it is made as any class's at its completion
        // (dotty's `Namer.processExports`): the forwarders of a value's members, and the table of
        // an object's, which its check builds.
        if cls.exports.len > 0 {
            self.syms.class_mut(c).has_exports = true;
            self.late_value_forwarders(c);
        }
        // Its entries meeting inherited alternatives are named where it is made, as after
        // `complete_class` (a std body's class typed after the final passes).
        self.late_naming_done();
        // Dotty 3.8.4 Typer.scala:3277-3290 types the parent call in superCtx and uses the dealiased parent symbol.
        let parent_ty = self.deref_alias_canonical(first_parent_ty);
        let extends_class = self.types.named_class(parent_ty).filter(|&k| self.syms.class(c).superclass == Some(k));
        if let (Some(k), None) = (extends_class, parent_args) {
            // A bare generic parent without an argument list came through the expected type or was refused where
            // it was resolved (`resolve_anon_parent`): nothing of it is typed ahead here.
            parent_args = self.type_parent_ctor_at(c, Some(first), k, Some(parent_ty), true, Some(false)).map(|(call, _)| call);
        }
        let parent_args = parent_args.filter(|call| extends_class.is_some() && (!call.args.is_empty() || call.via.is_some()));
        let first_expr = self.prog.exprs.len();
        self.check_class(c);
        let mut captures = self.captured_by(c, first_expr);
        self.add_accessor_captures(c, &mut captures);
        if let Some(k) = extends_class {
            self.capture_passed_on(parent_args, k, &mut captures);
        }
        // A class over a trait has its superclass's call from its check, in its own constructor.
        let at_creation = crate::tir::parent_call_at_creation(&self.syms, &self.types, c);
        let tclass = self.checked_class_mut(c).expect("the class was just checked");
        tclass.ctor_defaults = vec![None; captures.len()];
        tclass.ctor_params = captures.clone();
        if at_creation {
            tclass.parent_args = parent_args.map(|call| call.args);
            tclass.parent_via = parent_args.and_then(|call| call.via);
        }
        self.capture_through_nested(c, &captures);
        self.anon_captures.insert(c, captures);
        if let Some(call) = parent_args {
            self.anon_parent_args.insert(c, call);
        }
        self.anon_instance(c)
    }

    /// `new:` or `new { ... }`, a template without parents: its parent is the expected type where
    /// that is fully defined, free of skolems and its class (`underlyingClassRef`, through a prefix:
    /// `o.Inner`) one may extend, else `AnyRef`, as dotty's `typedNew` takes the prototype
    /// (`isFullyDefined`, `isSkolemFree`, `isEligible`: no final class, no top type but `AnyRef`),
    /// keeping the expected type, prefix and all, as the parent. A prefix that is no path is teq's
    /// widening of a skolem (`A#AProxy` for dotty's `?1.AProxy`, an unstable argument's). A class
    /// parent's constructor is called without arguments.
    fn type_parentless_anon(&mut self, d: DefId, cls: &'a ast::ClassDef, span: Span, expected: Option<TypeId>, inlined: bool, stored: bool) -> (TExprId, TypeId) {
        let file = self.env.file;
        let parent = expected.map(|e| self.zonk(e)).filter(|&e| !self.types.has_vars(e)).map(|e| self.dealias(e)).filter(|&e| match self.types.get(e) {
            Type::Nested(p, _) if !self.types.is_path(p) => false,
            Type::Class(..) | Type::Nested(..) => match self.types.named_class(e) {
                Some(k) => {
                    self.complete_class(k);
                    let info = self.syms.class(k);
                    info.mods & mods::FINAL == 0
                        && matches!(info.kind, ClassKind::Class | ClassKind::Trait)
                        && !self.is_builtin_type(e)
                }
                None => false,
            },
            _ => false,
        });
        let parent_ty = parent.unwrap_or(self.b.t_any_ref);
        let class_parent = self.class_of(parent_ty).filter(|&k| parent.is_some() && self.syms.class(k).kind == ClassKind::Class);
        let name = match self.product_class_name(file, d) {
            Some(n) => n,
            None => self.class_name_at(span, stored),
        };
        let c = self.syms.new_class(name, ClassKind::Anon, mods::FINAL, Owner::Local, file, Some(d), span);
        self.record_self_alias(c);
        self.note_made_at(c, span, stored);
        if !inlined {
            self.def_classes.insert(file.0 as usize, d, c);
            if self.made_watch {
                self.made_local.push(super::Made { file, anon: Some(d), class: c, drop: 0 });
            }
        }
        self.set_anon_env(c, Arc::new(self.env.clone()));
        self.enter_body(file, c, &cls.body);
        self.syms.class_mut(c).state().set(Completion::InProgress);
        self.set_parents(c, vec![(parent_ty, span)]);
        self.syms.class_mut(c).state().set(Completion::Done);
        if cls.exports.len > 0 {
            self.syms.class_mut(c).has_exports = true;
            self.late_value_forwarders(c);
        }
        let parent_args = class_parent
            .and_then(|k| self.type_parent_ctor(c, None, k, Some(parent_ty), true).map(|(call, _)| call))
            .filter(|call| !call.args.is_empty() || call.via.is_some());
        let first_expr = self.prog.exprs.len();
        self.check_class(c);
        let mut captures = self.captured_by(c, first_expr);
        if let Some(k) = class_parent {
            self.capture_passed_on(parent_args, k, &mut captures);
        }
        // A class over a trait has its superclass's call from its check, in its own constructor.
        let at_creation = crate::tir::parent_call_at_creation(&self.syms, &self.types, c);
        let tclass = self.checked_class_mut(c).expect("the class was just checked");
        tclass.ctor_defaults = vec![None; captures.len()];
        tclass.ctor_params = captures.clone();
        if at_creation {
            tclass.parent_args = parent_args.map(|call| call.args);
            tclass.parent_via = parent_args.and_then(|call| call.via);
        }
        self.capture_through_nested(c, &captures);
        self.anon_captures.insert(c, captures);
        if let Some(call) = parent_args {
            self.anon_parent_args.insert(c, call);
        }
        self.anon_instance(c)
    }

    /// The class named by the first parent, if it is one rather than a trait: `new C(args) { }`
    /// is a plain `new C(args)`, and a class is what a body cannot extend. `Err` for a parent
    /// that does not resolve, which has been reported.
    fn plain_class_parent(&mut self, ty: ast::TyExprId) -> Result<Option<ClassId>, ()> {
        let head = match self.cur_ast().ty(ty) {
            TyExpr::Apply(f, _) => f,
            _ => ty,
        };
        let ctor = self.resolve_type_ctor(head);
        if ctor == ERROR {
            return Err(());
        }
        let Some(class) = self.ctor_class(ctor) else { return Ok(None) };
        self.complete_class(class);
        Ok(matches!(self.syms.class(class).kind, ClassKind::Class | ClassKind::EnumCase).then_some(class))
    }

    /// Whether the parent is a JS trait, whose anonymous instance is a plain object.
    fn js_trait_parent(&mut self, ty: ast::TyExprId) -> bool {
        let head = match self.cur_ast().ty(ty) {
            TyExpr::Apply(f, _) => f,
            _ => ty,
        };
        let ctor = self.resolve_type_ctor(head);
        let Some(class) = self.ctor_class(ctor) else { return false };
        self.complete_class(class);
        let info = self.syms.class(class);
        info.kind == ClassKind::Trait && info.js != JsKind::Scala
    }

    /// The class a resolved type constructor names: a class, a class through its prefix, a
    /// generic one through its prefix (`[A] =>> o.C[A]`).
    fn ctor_class(&self, ctor: TypeId) -> Option<ClassId> {
        match self.types.get(ctor) {
            Type::Ctor(c) => Some(c),
            Type::Lambda(_, body) if matches!(self.types.get(body), Type::Nested(..)) => self.types.named_class(body),
            _ => self.types.named_class(ctor).filter(|_| !matches!(self.types.get(ctor), Type::This(_))),
        }
    }

    /// `new T { val a = e }` for a JS trait `T`: an object literal of the members the body gives,
    /// without the traits' `js.undefined` vals that the body leaves out, but for a native trait's
    /// instance. A member of a native trait may be left out; an abstract one of a JS trait has to be
    /// given.
    fn type_js_object(&mut self, cls: &'a ast::ClassDef, span: Span, expected: Option<TypeId>) -> (TExprId, TypeId) {
        let ast = self.cur_ast();
        let mut parents = Vec::with_capacity(cls.parents.len());
        for p in &cls.parents {
            let pspan = ast.ty_spans[p.ty.idx()];
            if !p.args.is_empty() {
                self.error(pspan, "a JS trait takes no constructor arguments");
            }
            let t = self.resolve_anon_parent(p.ty, expected);
            match self.class_of(t) {
                Some(c) if self.syms.class(c).kind == ClassKind::Trait && self.syms.class(c).js != JsKind::Scala => {
                    parents.push(t);
                }
                _ if t == ERROR => {}
                _ => self.error_by(crate::source::Group::PrepJSInterop, pspan, "the parents of an anonymous JS object have to be JS traits"),
            }
        }
        let Some((&first, rest)) = parents.split_first() else { return (self.prog.add(TExpr::Unit), ERROR) };
        let ty = rest.iter().fold(first, |acc, &p| self.types.inter(acc, p));
        // An instance of a native trait, which Scala.js refuses, keeps the literal it has always had:
        // the `js.undefined` vals of its non-native bases first, then the body's members in source order.
        let native = parents.iter().any(|&p| matches!(self.class_of(p), Some(c) if self.syms.class(c).js == JsKind::Native));

        // The bases of every parent, outermost last, each once.
        let mut bases: Vec<(ClassId, TypeId)> = Vec::new();
        for &p in &parents {
            let Type::Class(pc, _) = self.types.get(p) else { continue };
            let subst = self.owner_subst(p);
            for i in 0..self.syms.class(pc).base_types.len() {
                let bc = self.syms.class(pc).base_types[i].0;
                let bt = self.base_instance_at(pc, i);
                if !bases.iter().any(|&(c, _)| c == bc) {
                    bases.push((bc, self.types.subst(bt, &subst)));
                }
            }
        }
        let mut given: Vec<(crate::intern::Name, TExprId, bool)> = Vec::new();
        let mut names_given: Vec<crate::intern::Name> = Vec::new();
        for stmt in &cls.body {
            let (name, declared, rhs, stmt_span, assigns) = match *stmt {
                ast::Stmt::Def(d) => {
                    let def = ast.def(d);
                    match &def.kind {
                        DefKind::Val { pat: None, ty, rhs: Some(rhs) } if def.mods & mods::LAZY == 0 => {
                            (def.name, *ty, *rhs, def.span, false)
                        }
                        DefKind::Val { rhs, .. } => {
                            // The reference has a record of its own there in two of the cases: a val
                            // without an initialiser is its typer's to refuse (a declaration outside a
                            // class), a lazy one its overriding checks' (it may not override the
                            // trait's val); a pattern is refused by teq alone.
                            let group = if rhs.is_none() {
                                crate::source::Group::Typer
                            } else if def.mods & mods::LAZY != 0 {
                                crate::source::Group::RefChecks
                            } else {
                                crate::source::Group::Own
                            };
                            self.error_by(group, def.span, "a val of an anonymous JS object needs an initialiser and cannot be lazy");
                            continue;
                        }
                        _ => {
                            let msg = format!(
                                "{} cannot be defined in an anonymous JS object, which holds vals and assignments to \
                                 the vars of its trait; write a class for methods",
                                self.name_str(def.name)
                            );
                            self.error_by(crate::source::Group::Own, def.span, msg);
                            continue;
                        }
                    }
                }
                ast::Stmt::Expr(e) => match ast.expr(e) {
                    ast::Expr::Assign(lhs, rhs) if matches!(ast.expr(lhs), ast::Expr::Ident(_)) => {
                        let ast::Expr::Ident(n) = ast.expr(lhs) else { unreachable!() };
                        (n, None, rhs, ast.expr_span(e), true)
                    }
                    _ => {
                        self.error_by(
                            crate::source::Group::Own,
                            ast.expr_span(e),
                            "an anonymous JS object holds vals and assignments to the vars of its trait only",
                        );
                        continue;
                    }
                },
                ast::Stmt::Import(_) => {
                    self.error_by(crate::source::Group::Own, span, "imports are not supported in an anonymous JS object");
                    continue;
                }
            };
            let Some((sym, owner_ty)) = self.find_member(ty, name) else {
                let msg = format!("value {} is not a member of {}", self.name_str(name), self.show(self.widen_lit(ty)));
                self.error(stmt_span, msg);
                self.type_expr(rhs, None);
                continue;
            };
            let kind = self.syms.sym(sym).kind;
            let (has_params, ret) = {
                let sig = self.sig_of(sym);
                (!sig.clauses.is_empty(), sig.ret)
            };
            if has_params || kind == SymKind::Given {
                let msg = format!("{} is a method of {}; an anonymous JS object gives vals only", self.name_str(name), self.show(ty));
                self.error_by(crate::source::Group::Own, stmt_span, msg);
                self.type_expr(rhs, None);
                continue;
            }
            if assigns && kind != SymKind::Var {
                let msg = format!("reassignment to val {}", self.name_str(name));
                self.error(stmt_span, msg);
            }
            if names_given.contains(&name) {
                let msg = format!("{} is given twice", self.name_str(name));
                self.error(stmt_span, msg);
            }
            names_given.push(name);
            let subst = self.owner_subst(owner_ty);
            let member_ty = self.types.subst(ret, &subst);
            let target = match declared {
                Some(t) => {
                    let t = self.resolve_type(t);
                    if !self.is_sub(t, member_ty) {
                        let msg = format!(
                            "type mismatch: {} is declared as {} in {}, found {}",
                            self.name_str(name),
                            self.show(member_ty),
                            self.show(ty),
                            self.show(t)
                        );
                        self.error_by(crate::source::Group::RefChecks, stmt_span, msg);
                    }
                    t
                }
                None => member_ty,
            };
            let te = self.check_expr(rhs, target);
            let assigns_optional = !native
                && assigns
                && kind == SymKind::Var
                && !self.is_abstract_member(sym)
                && matches!(self.syms.sym(sym).owner, Owner::Class(c) if self.syms.class(c).js == JsKind::Object);
            given.push((self.syms.js_member_name(sym), te, assigns_optional));
        }

        let mut items: Vec<TExprId> = Vec::new();
        let mut missing: Vec<String> = Vec::new();
        let mut seen: Vec<crate::intern::Name> = Vec::new();
        for &(bc, _) in &bases {
            let (kind, js) = (self.syms.class(bc).kind, self.syms.class(bc).js);
            if kind != ClassKind::Trait || js == JsKind::Scala {
                continue;
            }
            for m in self.syms.class(bc).member_order.clone() {
                let mname = self.syms.sym(m).name;
                // An abstract var's setter is the var's property, given or missing with it.
                if seen.contains(&mname) || names_given.contains(&mname) || self.syms.sym(m).mods & crate::ast::mods::SETTER != 0 {
                    continue;
                }
                seen.push(mname);
                if js == JsKind::Object && self.is_abstract_member(m) {
                    missing.push(self.name_str(mname));
                } else if native && js == JsKind::Object && matches!(self.syms.sym(m).kind, SymKind::Val | SymKind::Var) {
                    let key = self.name_str(self.syms.js_member_name(m));
                    let key = self.prog.add_str(&key);
                    items.push(self.prog.add(TExpr::Str(key)));
                    items.push(self.prog.add(TExpr::Unit));
                }
            }
        }
        if !missing.is_empty() {
            missing.sort();
            let msg = format!("the anonymous JS object does not implement abstract member(s): {}", missing.join(", "));
            self.error_by(crate::source::Group::RefChecks, span, msg);
        }

        // Scala.js creates the fields of the body's vals before it runs the body's assignments to
        // the traits' optional vars, and every initialiser in source order: a val after the first
        // such assignment holds its key's place with `undefined` ahead of it, and the val's own
        // pair later in the literal sets the value without moving the key. A `__proto__` pair sets
        // the prototype rather than a property, and a literal may hold it once.
        let (before, after) = given.split_at(given.iter().position(|&(_, _, assigns)| assigns).unwrap_or(given.len()));
        let held = after
            .iter()
            .filter(|&&(name, _, assigns)| !assigns && self.name_ref(name) != "__proto__")
            .map(|&(name, _, _)| (name, None));
        let gives = |&(name, te, _): &(crate::intern::Name, TExprId, bool)| (name, Some(te));
        let pairs: Vec<_> = before.iter().map(gives).chain(held).chain(after.iter().map(gives)).collect();
        for (name, value) in pairs {
            let key = self.name_str(name);
            let key = self.prog.add_str(&key);
            items.push(self.prog.add(TExpr::Str(key)));
            items.push(match value {
                Some(te) => te,
                None => self.prog.add(TExpr::Unit),
            });
        }
        let l = self.prog.list(&items);
        let te = self.prog.add(TExpr::ObjLit(l));
        if self.capturing() {
            self.capture_form(te, crate::tir::capture::Form::JsObject(ty));
        }
        (te, ty)
    }

    /// A generic trait named without its type arguments takes them from the expected type.
    fn resolve_anon_parent(&mut self, ty: ast::TyExprId, expected: Option<TypeId>) -> TypeId {
        let ast = self.cur_ast();
        if let TyExpr::Apply(..) = ast.ty(ty) {
            return self.resolve_type(ty);
        }
        let ctor = self.resolve_type_ctor(ty);
        let c = match self.types.get(ctor) {
            Type::Ctor(c) => c,
            // A generic class through its prefix (`[S] =>> context.NonAcceptingState[S]`) takes
            // the arguments of the expected type over that prefix.
            Type::Lambda(_, body) if matches!(self.types.get(body), Type::Nested(..)) => {
                let c = self.types.named_class(body);
                let from_expected = self.concrete_expected(expected).map(|t| self.dealias(t));
                if let (Some(c), Some(t)) = (c, from_expected) {
                    if let Type::Class(ec, args) = self.types.get(self.types.strip_nested(t)) {
                        if ec == c {
                            let args = self.types.items(args).to_vec();
                            return self.applied_ctor(ctor, &args);
                        }
                    }
                }
                match c {
                    Some(c) => c,
                    None => return ctor,
                }
            }
            _ => return ctor,
        };
        let from_expected = self.concrete_expected(expected).map(|t| self.dealias(t));
        if let Some(t) = from_expected {
            if let Type::Class(ec, _) = self.types.get(t) {
                if ec == c {
                    return t;
                }
            }
        }
        let msg = format!(
            "the type arguments of {} cannot be inferred here; write them out",
            self.name_str(self.syms.class(c).name)
        );
        self.error_by(crate::source::Group::Own, ast.ty_spans[ty.idx()], msg);
        ERROR
    }

    /// scalac's `Outer$$anon$1`, with the position of the expression (`Program::position`) in
    /// the place of the number, so that the name depends on the source alone. A class made
    /// while an inline method expands carries the position of the outermost call site as well,
    /// and those the call makes at one expression (a body expanded once per field) are numbered in the order
    /// the call makes them; the initialiser of `val a, b` is typed once per name, and the
    /// classes made after the first take a further number the same way.
    pub(super) fn anon_name(&mut self, span: Span) -> crate::intern::Name {
        let file = self.env.file;
        let site = self.expansion_site(span);
        let repeat = self.anon_sites.entry((file, span.start, site)).or_insert(0);
        *repeat += 1;
        let repeat = *repeat;
        if let Some(log) = self.inlining.anon_log.as_mut() {
            log.push((file, span.start, site));
        }
        if self.made_watch {
            self.made_counts.push(super::MadeCount { key: (file, span.start, site), drop: 0 });
        }
        let enclosing = match self.innermost_class() {
            Some(c) => self.name_str(self.syms.class(c).name),
            None => {
                let path = &self.source(self.env.file).path;
                let file = path.rsplit(['/', '\\']).next().unwrap_or(path);
                format!("{}$package", file.strip_suffix(".scala").unwrap_or(file))
            }
        };
        let mut name = format!("{}$$anon${}", enclosing, self.prog.position(file, span.start));
        if let Some((site_file, site_start)) = site {
            name.push_str(&format!("${}", self.prog.position(site_file, site_start)));
        }
        if repeat > 1 {
            name.push_str(&format!("${}", repeat));
        }
        self.interner.intern(&name)
    }

    /// The name of the copy of a named local class a stored inline body makes, for the expansion
    /// under way: its own name with the outermost site's position and the repetition at that
    /// site, counted as `anon_name` counts, so that each expansion's class is a class of its own
    /// (the emitter adds the class's position, as for any named local class).
    pub(super) fn local_class_name(&mut self, span: Span, name: crate::intern::Name) -> crate::intern::Name {
        let file = self.env.file;
        let site = self.expansion_site(span);
        let repeat = self.anon_sites.entry((file, span.start, site)).or_insert(0);
        *repeat += 1;
        let repeat = *repeat;
        if let Some(log) = self.inlining.anon_log.as_mut() {
            log.push((file, span.start, site));
        }
        if self.made_watch {
            self.made_counts.push(super::MadeCount { key: (file, span.start, site), drop: 0 });
        }
        let mut text = self.name_str(name);
        if let Some((site_file, site_start)) = site {
            text.push_str(&format!("${}", self.prog.position(site_file, site_start)));
        }
        if repeat > 1 {
            text.push_str(&format!("${}", repeat));
        }
        self.interner.intern(&text)
    }

    /// The place the copies of the class `c` of a stored body are counted at (`local_class_name`):
    /// its definition's place in the product it was converted from, which tells its classes
    /// apart where the converted body gives them one span; else its span.
    pub(super) fn copy_naming_span(&self, c: ClassId) -> Span {
        let info = self.syms.class(c);
        match self.product_position(info.file, info.def) {
            Some((_, offset)) => Span { start: offset, end: offset },
            None => info.span,
        }
    }

    /// Names the class `c` a product's inline body declares, entered again at each expansion of
    /// the body it is retyped for, by the expansion's site and repetition, as the copy of a
    /// stored body's class is (`C$<site>`): the class of the definition's place alone would be
    /// every expansion's name. A body read from a pickle without teq's origins (scalac's) is
    /// named so too; its repetitions are counted at the definition's place in the product,
    /// which tells the classes of one body apart where the converted body gives them one span.
    pub(super) fn name_retyped_product_class(&mut self, c: ClassId) {
        let (file, def, span, name) = {
            let info = self.syms.class(c);
            (info.file, info.def, info.span, info.name)
        };
        let place = self.product_position(file, def);
        if self.inline.sites.is_empty() || (place.is_none() && !self.is_body_file(file)) {
            return;
        }
        let key = place.map_or(span, |(_, offset)| Span { start: offset, end: offset });
        let name = self.local_class_name(key, name);
        self.syms.class_mut(c).name = name;
        self.note_made_at(c, span, false);
    }

    /// The outermost call site of the expansion under way, when the expression at `span` of the
    /// current file is not that site itself.
    fn expansion_site(&self, span: Span) -> Option<(FileId, u32)> {
        let here = (self.env.file, span.start);
        self.inline.sites.first().map(|s| (s.file, s.span.start)).filter(|&s| s != here)
    }

    /// The file whose typing makes what is typed now: the file of the outermost call site of
    /// the expansion under way, which makes the expansion again when it is typed again, or
    /// the file being typed.
    pub(super) fn typing_unit(&self) -> FileId {
        self.inline.sites.first().map_or(self.env.file, |s| s.file)
    }

    /// The name a converted product's anonymous class `d` of the pseudo file `file` had in its
    /// producer's build, which its origins record.
    fn product_class_name(&mut self, file: FileId, d: DefId) -> Option<crate::intern::Name> {
        let loaded = self.loaded.as_ref()?;
        let name = loaded.product_places.get(&(file, d))?.name.clone()?;
        Some(self.interner.intern(&name))
    }

    /// The token and offset of a converted product's definition in its source.
    fn unconverted_product_place(&mut self, c: ClassId) -> Option<(u64, u32)> {
        if self.syms.class(c).def.is_some() {
            return None;
        }
        let lc = self.loaded.as_ref()?.classes.get(&c).copied()?;
        let (source, offset) = if self.forked && crate::shared::lock_depth() == 0 {
            self.with_loader(|w| w.loaded_mut().definition_place(lc.file, lc.addr))?
        } else {
            self.loaded_mut().definition_place(lc.file, lc.addr)?
        };
        Some((self.loaded.as_ref()?.product_sources[source as usize].1, offset))
    }

    fn product_position(&self, file: FileId, def: Option<DefId>) -> Option<(u64, u32)> {
        let loaded = self.loaded.as_ref()?;
        let place = loaded.product_places.get(&(file, def?))?;
        Some((loaded.product_sources[place.source as usize].1, place.offset))
    }

    /// The name of an anonymous class made at `span`: `anon_name`'s, or, for a class the stored
    /// body of an inline method makes, none of the output's, which the copy an expansion makes
    /// takes (`InlineDefinition::classes`): the definition check consumes no name.
    fn class_name_at(&mut self, span: Span, stored: bool) -> crate::intern::Name {
        if stored {
            return self.interner.intern("$stored");
        }
        self.anon_name(span)
    }

    /// Records the anonymous class `c` made at `span` as the expansion site's, when one is under
    /// way: the site's module holds it, and the site's file being typed again makes it anew. A
    /// class the stored body makes is the record's, noted with it.
    pub(super) fn note_made_at(&mut self, c: ClassId, span: Span, stored: bool) {
        if stored {
            self.note_stored_class(c);
            return;
        }
        if let Some((file, _)) = self.expansion_site(span) {
            self.syms.class_mut(c).made_at = Some(file);
        }
        if self.capturing() {
            self.capture_expansion_class(c);
        }
    }

    /// Records the environment `env` the local or anonymous class `c` is made in (`anon_envs`). On a
    /// fork it is every worker's where the class is made, as a reader holding the class reads the
    /// records the environment names, made before it: a class of this worker's own chunk has it in
    /// the worker's entries, which the merge places, and in the shared ones at once (at the
    /// release, under the loader's lock), which the merge drops (`merge_own_where`); a shared class,
    /// made under the lock, has it shared at the release unless it names a record of this worker's
    /// own chunk, which the merge renumbers in the worker's entries alone.
    pub(super) fn set_anon_env(&mut self, c: ClassId, env: Arc<Env>) {
        // What the worker holds beyond the environment where the class is made, for the checks of its inline members
        // (`Worker::made_of`). The given whose initialiser holds the class is none of it: a search inside a class is
        // past the reach of the given being defined (dotty's `Implicits.comesTooLate`, whose walk of the search's
        // owners answers false at the first owner that is a class), so the given is a candidate in a member's body.
        let made = super::inline::Made { defining: None, ..self.made_here(false) };
        self.inline.made_classes.insert(c, made);
        let mut standing = self.standing_here();
        standing.settings.defining = None;
        self.inline.standing_classes.insert(c, standing);
        if !self.forked {
            self.anon_envs.insert(c, env);
        } else if c.0 >= crate::arena::LOCAL_BASE {
            self.anon_envs.local.insert(c, env.clone());
            if crate::shared::lock_depth() > 0 {
                self.anon_envs.insert_shared(c, env);
            } else {
                self.anon_envs.publish(c, env);
            }
        } else if self.anon_envs.to_shared && !names_own_records(&env) {
            self.anon_envs.insert(c, env);
        } else {
            self.anon_envs.local.insert(c, env);
        }
    }

    pub fn anon_env(&self, c: ClassId) -> Env {
        match self.anon_envs.get(&c) {
            Some(env) => (**env).clone(),
            None => {
                self.env_of_peer_class(c);
                Env { file: self.syms.class(c).file, frames: Vec::new(), imports: Vec::new(), import_limit: None, visible_imports: None }
            }
        }
    }

    /// A local class's environment this worker lacks (`anon_envs`): on a fork, the class another
    /// worker made, whose environment is shared where the class is made (`set_anon_env`) unless it
    /// is a shared class whose environment names that worker's own records, made under the
    /// loader's lock in the middle of that worker's own typing. The build is given to one worker,
    /// whose walk reads it; the reason says whose chunk the class is in and which worker reads it,
    /// with the reader's frames under `RUST_BACKTRACE`. A class of this worker's own chunk with
    /// none is one whose environment is not recorded yet (the copy of a stored body's class,
    /// recorded where the walk meets its creation, `settle_class_body`), which one worker's walk
    /// reads alike: no give-way.
    pub(super) fn env_of_peer_class(&self, c: ClassId) {
        if self.forked && self.syms.class(c).owner == Owner::Local && !self.syms.classes.is_own(c.0) {
            self.need_serial(|| {
                let whose = if c.0 >= crate::arena::LOCAL_BASE { format!("worker {}'s own", (c.0 - crate::arena::LOCAL_BASE) / crate::arena::WORKER_SPAN) } else { "shared".to_string() };
                let frames = std::backtrace::Backtrace::capture();
                let frames = if frames.status() == std::backtrace::BacktraceStatus::Captured { format!("; read at:\n{}", frames) } else { String::new() };
                format!("a local class's environment another worker holds ({}, {}, read by worker {}){}", self.name_str(self.syms.class(c).name), whose, self.worker, frames)
            });
        }
    }

    /// The locals of the creation site that the class body refers to: everything typed since
    /// `first` belongs to the body, apart from definitions completed on demand meanwhile, whose
    /// references to the same locals only add unused constructor parameters.
    pub(super) fn captured_by(&mut self, c: ClassId, first: usize) -> Vec<SymId> {
        let visible = self.visible_to_class(c);
        // The code of a hole inside a quote runs at the outer level and captures nothing; the
        // class is copied for each run of the quote with its holes filled (`Copier::class`).
        let quoted = self.quote.level > 0;
        let mut captures: Vec<SymId> = Vec::new();
        for i in first..self.prog.exprs.len() {
            let s = match self.prog.exprs[i] {
                TExpr::Local(s) | TExpr::CallStatic(s, _) => s,
                _ => continue,
            };
            if quoted && self.quote.in_hole_filler(i) {
                continue;
            }
            if visible.contains(&s) && !captures.contains(&s) {
                captures.push(s);
            }
        }
        self.note_lifted(c, visible);
        captures
    }

    /// The locals a class made where `anon_envs` says can capture: those of the scopes there, of
    /// the call site's where it stands in an inline body, the enclosing instances' `this`, and
    /// the locals of the expansions around it with their receivers' proxies.
    pub(super) fn visible_to_class(&mut self, c: ClassId) -> Vec<SymId> {
        let Some(env) = self.anon_envs.get(&c).cloned() else {
            self.env_of_peer_class(c);
            return Vec::new();
        };
        // A class in an inline body also sees the call site's scope, where `summonInline`
        // finds its givens.
        let site = self.inline.site_env.clone();
        let mut visible: Vec<SymId> = Vec::new();
        for frame in env.frames.iter().chain(site.iter().flat_map(|e| e.frames.iter())) {
            match frame {
                Frame::Locals { names, givens, .. } => {
                    visible.extend(names.iter().map(|&(_, s)| s));
                    visible.extend(givens.iter().copied());
                }
                Frame::Class(k) | Frame::Ctor(k) => {
                    if let Some(o) = self.outer_class(*k) {
                        visible.push(self.outer_this_sym(o));
                    }
                    if let Some(&s) = self.outer_this.get(k) {
                        visible.push(s);
                    }
                    // In an inline body `this` of the method's class is the receiver's local,
                    // whether or not a class elsewhere reads the class's `this` through its own.
                    if let Some((Some(local), _)) = self.inline_this(*k) {
                        visible.push(local);
                    }
                }
            }
        }
        // A class in a nested expansion reads the locals of the expansions around it.
        for locals in &self.inline.outer_locals {
            visible.extend(locals.iter().copied());
        }
        // And the instance each of those expansions stands in (`frame_class`), which is a class
        // of another expansion's body where the call stands in one: no frame here says it.
        for site in &self.inline.sites {
            if let Some(&s) = site.frame_class.and_then(|k| self.outer_this.get(&k)) {
                if !visible.contains(&s) {
                    visible.push(s);
                }
            }
        }
        // And the receivers' proxies of those expansions: a nested expansion whose receiver or
        // argument is an outer receiver's proxy, held in place, reads that proxy in its body
        // (`leaf()` on `this` in the method of the class `derived` makes), and a class the nested
        // body makes takes it as a free variable, as dotty's `LambdaLift` does. `inline_this`
        // above names the innermost expansion's proxy of a class alone.
        for &(_, proxy, _) in &self.inline.this {
            if let Some(s) = proxy {
                if !visible.contains(&s) {
                    visible.push(s);
                }
            }
        }
        // A class made while a given's search is open reads that given's lazy local (`open_knots`).
        visible.extend(self.open_knots());
        visible
    }

    /// The arguments that hand a lifted class what it captures. The `this` of a class the body
    /// names is the enclosing instance, or the receiver of the inline expansion the class is
    /// created in; `inside` the class itself every capture is read from its own field.
    pub(super) fn capture_args(&mut self, captures: &[SymId], inside: bool, selfs: &[(SymId, TExprId)]) -> Vec<TExprId> {
        let this_class = self.innermost_class();
        let mut args = Vec::with_capacity(captures.len());
        for &s in captures {
            let stands_for = self.outer_this.find(|_, &sym| sym == s).map(|(k, _)| k);
            let e = match stands_for {
                _ if inside => TExpr::Local(s),
                Some(k) if Some(k) == this_class => TExpr::This,
                // At the level of an expansion's body `this` is the instance of the class the
                // expansion stands in (`frame_class`), whatever class the body was written in.
                Some(k) if Some(k) == self.frame_class() => TExpr::This,
                // The `this` of an enclosing object is the object itself.
                Some(k) if self.syms.class(k).kind == ClassKind::Object => TExpr::Module(k),
                Some(k) => match self.inline_this(k) {
                    Some((Some(local), _)) => TExpr::Local(local),
                    Some((None, _)) => TExpr::This,
                    None => match self.outer_instance_beside(k) {
                        Some(e) => {
                            args.push(e);
                            continue;
                        }
                        None => TExpr::Local(s),
                    },
                },
                // The val of a local object, read inside the object's own body, is `this`.
                None => match selfs.iter().find(|&&(v, _)| v == s) {
                    Some(&(_, this)) => {
                        args.push(this);
                        continue;
                    }
                    None => TExpr::Local(s),
                },
            };
            args.push(self.prog.add(e));
        }
        args
    }

    /// The outer instance a parent class nested in `o` takes where the code does not stand in
    /// `o`, as scalac passes the parent type's prefix: the nearest enclosing instance that
    /// derives from `o` or has it in its self type (`object PatchImplicitRule extends Rule(..)`
    /// in a module trait of the cake), or, for an object nested in a class, the object read from
    /// the enclosing instance that holds it (`P.this.Helpers` for `object Two extends
    /// Helpers.Base(2)`).
    fn outer_instance_beside(&mut self, o: ClassId) -> Option<TExprId> {
        if self.inside_class(o) {
            return None;
        }
        let frames: Vec<ClassId> = self.env.frames.iter().rev().filter_map(|f| match f {
            Frame::Class(k) => Some(*k),
            _ => None,
        }).collect();
        for k in frames {
            if self.derives_from(k, o) || self.self_type_derives(k, o) {
                return Some(self.this_ref(k));
            }
        }
        let val = self.syms.class(o).inner_object?;
        let Owner::Class(h) = self.syms.sym(val).owner else { return None };
        let holder = self.holder_of(h);
        if holder != h && !self.derives_from(holder, h) || !self.inside_class(holder) {
            return None;
        }
        let recv = self.this_ref(holder);
        Some(self.prog.add(TExpr::Field(recv, val)))
    }

    /// The local objects whose bodies the code being typed stands in, each with the expression
    /// that is `this` of it here: what a capture of the object's own val stands for.
    pub(super) fn enclosing_object_selfs(&mut self) -> Vec<(SymId, TExprId)> {
        let objects: Vec<(ClassId, SymId)> = self
            .env
            .frames
            .iter()
            .filter_map(|f| match f {
                Frame::Class(k) => self.syms.class(*k).local_module.map(|s| (*k, s)),
                _ => None,
            })
            .collect();
        // The class reads the capture as the lazy val it names, so `this` goes in as a thunk.
        objects
            .into_iter()
            .map(|(k, s)| {
                let this = self.this_ref(k);
                (s, self.prog.add(TExpr::Lambda(crate::ast::ListRef::EMPTY, this)))
            })
            .collect()
    }

    /// The object nested in a class or trait whose lazy val is `v`, read from the enclosing
    /// instance that holds it, where the code stands in that class or one deriving from it.
    pub(super) fn inner_object_ref(&mut self, v: SymId) -> Option<TExprId> {
        let Owner::Class(o) = self.syms.sym(v).owner else { return None };
        let holder = self.holder_of(o);
        if !self.inside_class(holder) {
            return None;
        }
        let recv = self.this_ref(holder);
        Some(self.prog.add(TExpr::Field(recv, v)))
    }

    /// Whether the code being typed stands in the body of the local class `c`.
    fn inside_class(&self, c: ClassId) -> bool {
        self.env.frames.iter().any(|f| matches!(f, Frame::Class(k) if *k == c))
    }

    /// `new C(args)`: for a named local class the captures come first, once the class has been
    /// checked and they are known; a `new` typed before that is completed then.
    pub fn new_instance(&mut self, c: ClassId, args: ast::ListRef, span: Span) -> TExprId {
        self.creation(c, None, args, span)
    }

    /// A creation of `c` through its constructor `via`, the primary without one. Every constructor of a
    /// class takes the same things first, the enclosing instance of a class nested in a class and what a
    /// local class captures, so each creation passes them the one way (dotty's `LambdaLift.addFreeArgs` at
    /// every application of a constructor, each of which `Dependencies` gives its class's free variables).
    pub(super) fn creation(&mut self, c: ClassId, via: Option<SymId>, args: ast::ListRef, span: Span) -> TExprId {
        let e = self.creation_node(c, via, args, span);
        self.forward_note_creation(e, c, span);
        e
    }

    fn creation_node(&mut self, c: ClassId, via: Option<SymId>, args: ast::ListRef, span: Span) -> TExprId {
        let made = |args: ast::ListRef| match via {
            Some(s) => TExpr::NewVia(s, args),
            None => TExpr::New(c, args),
        };
        if let Some(o) = self.outer_class(c) {
            let inside = self.inside_class(c);
            let outer = self.new_outer_arg(c, o, span);
            // A default the creation leaves to the constructor's getter takes the enclosing
            // instance the creation passes, its receiver (`retarget_defaults`).
            let of = match via {
                Some(s) => DefaultOf::Method(s),
                None => DefaultOf::Ctor(c),
            };
            self.retarget_defaults(args, of, of, |w| w.prior_copy(outer));
            // A product's body names a secondary constructor's getter as its class's (`<init>$default$N` on the
            // companion, `member_default_getter`), and it takes that instance too.
            if via.is_some() {
                self.retarget_defaults(args, DefaultOf::Ctor(c), DefaultOf::Ctor(c), |w| w.prior_copy(outer));
            }
            let mut items = vec![outer];
            // What the class takes of its lifted owner's captures, passed here where the owner
            // is done; inside the owner they are given once it is (`capture_through_nested`).
            if let Some(captures) = self.anon_captures.get(&c).cloned() {
                if self.lifted_owner(c).is_some_and(|l| !self.inside_class(l)) {
                    let selfs = self.enclosing_object_selfs();
                    items.extend(self.capture_args(&captures, inside, &selfs));
                }
            }
            items.extend_from_slice(&self.prog.expr_list(args).to_vec());
            let l = self.prog.list(&items);
            return self.prog.add(made(l));
        }
        let info = self.syms.class(c);
        if info.owner != Owner::Local || info.kind == ClassKind::Anon {
            return self.prog.add(made(args));
        }
        // A class of the block made across a trait a class owns: through the proxy factory the
        // class of the block holds (`proxies.rs`), which makes it through its primary constructor.
        if let (None, Some(r)) = (via, self.held_holder_of_class(c)) {
            if let Some(te) = self.held_new(r, c, args) {
                return te;
            }
        }
        let inside = self.inside_class(c);
        let selfs = self.enclosing_object_selfs();
        match self.anon_captures.get(&c).cloned() {
            Some(captures) => {
                let mut items = self.capture_args(&captures, inside, &selfs);
                items.extend_from_slice(&self.prog.expr_list(args).to_vec());
                let l = self.prog.list(&items);
                self.prog.add(made(l))
            }
            None => {
                let e = self.prog.add(made(args));
                self.local_news.push((c, e, inside, selfs));
                e
            }
        }
    }

    /// A lifted parent call keeps the post-pickler arguments after its captures and written arguments.
    pub(super) fn replace_parent_args(&mut self, c: ClassId, args: ast::ListRef) {
        let Some(tc) = self.checked_class_mut(c) else { return };
        let completed = tc.java_enum.map(|k| k.added_args(tc.parent_args));
        tc.parent_args = Some(args);
        if let Some(tail) = completed {
            let mut items = self.prog.expr_list(args).to_vec();
            items.extend_from_slice(self.prog.expr_list(tail));
            let full = self.prog.list(&items);
            self.checked_class_mut(c).unwrap().java_enum.as_mut().unwrap().args = full;
        }
    }

    /// What an anonymous class passes on to a second constructor of the local class `k` it extends: that
    /// constructor takes its class's captures first (`ctors_take_captures`), and the anonymous class, whose
    /// constructor makes the call, captures them too.
    fn capture_passed_on(&mut self, parent_args: Option<ParentCall>, k: ClassId, captures: &mut Vec<SymId>) {
        let Some(call) = parent_args.filter(|call| call.via.is_some()) else { return };
        let lead = self.anon_captures.get(&k).map_or(0, |held| held.len());
        let passed: Vec<TExprId> = self.prog.expr_list(call.args).iter().take(lead).copied().collect();
        for a in passed {
            if let TExpr::Local(s) = self.prog.expr(a) {
                if !captures.contains(&s) {
                    captures.push(s);
                }
            }
        }
    }

    /// Every constructor of `c` takes what the class captures (dotty's `Dependencies`: the constructors of a
    /// local class are local, each with the class's free variables; `LambdaLift.addFreeParams` adds the
    /// parameters to each one's definition): the second constructors' own parameters get `added` at `at`,
    /// the place the primary's take them at.
    pub(super) fn ctors_take_captures(&mut self, c: ClassId, at: usize, added: &[SymId]) {
        let ctors = self.checked_class(c).map_or(Vec::new(), |tc| tc.ctors.clone());
        for f in ctors {
            let params = &mut self.prog.funs[f.idx()].params;
            let at = at.min(params.len());
            params.splice(at..at, added.iter().copied());
        }
    }

    /// The enclosing instance a creation of `c`, a class nested in a class, takes where the code
    /// being typed stands inside that class's holder and outside `c`: `O.this` (`new_outer_arg`),
    /// known before the creation's arguments.
    pub(super) fn enclosing_outer_of(&mut self, c: ClassId) -> Option<TExprId> {
        let o = self.outer_class(c)?;
        let holder = self.holder_of(o);
        let enclosed = self.env.frames.iter().any(|f| matches!(f, Frame::Class(k) if *k == holder));
        (enclosed && !self.inside_class(c)).then(|| self.this_ref(holder))
    }

    /// The enclosing instance an instance of `c`, a class nested in the class `o`, is made
    /// with, its constructors' first argument (dotty's `ExplicitOuter.OuterOps.args`): `this` of
    /// the enclosing instance deriving from `o`, the outer instance inside `c` itself (the outer
    /// parameter in one of its secondary constructors, `ctor_outer`), a placeholder that the
    /// prefix's value takes the place of where it is made through one (`prefix_outer`).
    pub(super) fn new_outer_arg(&mut self, c: ClassId, o: ClassId, span: Span) -> TExprId {
        let outer = self.outer_this_sym(o);
        let inside = self.inside_class(c);
        let holder = self.holder_of(o);
        let enclosed = self.env.frames.iter().any(|f| matches!(f, Frame::Class(k) if *k == holder));
        if !inside && !enclosed && !self.new_prefixed && !self.is_library_class(c) {
            let msg = format!("not supported yet: an instance of {}, a class nested in a class, made outside that class", self.name_str(self.syms.class(c).name));
            self.error_by(crate::source::Group::Own, span, msg);
        }
        if !inside && enclosed {
            return self.this_ref(holder);
        }
        self.capture_args(&[outer], inside, &[])[0]
    }

    /// The local class `c` has been checked: what its body captures leads its constructor
    /// parameters, and the instances created so far get those arguments.
    pub(super) fn finish_local_class(&mut self, c: ClassId, first: usize) {
        let mut captures = self.captured_by(c, first);
        self.add_accessor_captures(c, &mut captures);
        // A local companion holds its class's default getters (`Desugar.classDef`'s
        // `companionDefs`): it captures what they read, before the capture lowering.
        let reads = self.companion_default_reads(c);
        if !reads.is_empty() {
            let visible = self.visible_to_class(c);
            captures.extend(reads.into_iter().filter(|s| visible.contains(s) && !captures.contains(s)).collect::<Vec<_>>());
        }
        // A class mixing in a local trait of the block not checked yet forwards to the trait's
        // members once it is, with what they read (`finish_deferred_classes`).
        if self.waits_for_local_trait(c) {
            self.deferred_classes.push((c, captures));
            return;
        }
        self.settle_local_class(c, captures);
    }

    /// The local class `c` captures `captures`: they lead its constructor parameters, and the
    /// instances created so far get those arguments.
    pub(super) fn settle_local_class(&mut self, c: ClassId, captures: Vec<SymId>) {
        let n = captures.len();
        if let Some(tc) = self.checked_class_mut(c) {
            tc.ctor_params.splice(0..0, captures.iter().copied());
            tc.ctor_defaults.splice(0..0, std::iter::repeat(None).take(n));
            tc.captures = n;
        }
        self.ctors_take_captures(c, 0, &captures);
        self.anon_captures.insert(c, captures.clone());
        let pending: Vec<(TExprId, bool, Vec<(SymId, TExprId)>)> =
            self.local_news.iter().filter(|(k, _, _, _)| *k == c).map(|(_, e, inside, selfs)| (*e, *inside, selfs.clone())).collect();
        self.local_news.retain(|(k, _, _, _)| *k != c);
        for (e, inside, selfs) in pending {
            let (via, args) = match self.prog.expr(e) {
                TExpr::New(_, args) => (None, args),
                TExpr::NewVia(s, args) => (Some(s), args),
                _ => continue,
            };
            let rest = self.prog.expr_list(args).to_vec();
            let mut items = self.capture_args(&captures, inside, &selfs);
            items.extend(rest);
            let l = self.prog.list(&items);
            self.prog.exprs[e.idx()] = match via {
                Some(s) => TExpr::NewVia(s, l),
                None => TExpr::New(c, l),
            };
        }
        self.capture_through_nested(c, &captures);
    }

    /// What the defaults of the constructors of the class whose companion is the object `m` read:
    /// the getters `Desugar.classDef` makes members of the companion (`companionDefs`).
    pub(super) fn companion_default_reads(&mut self, m: ClassId) -> Vec<SymId> {
        let mut found = Vec::new();
        let info = self.syms.class(m);
        if info.local_module.is_none() && info.inner_object.is_none() {
            return found;
        }
        let Some(k) = info.companion else { return found };
        let Some(index) = self.prog_index.class(&self.prog, k) else { return found };
        let tc = &self.prog.classes[index];
        let roots: Vec<TExprId> =
            tc.ctor_defaults.iter().flatten().copied().chain(tc.ctors.iter().flat_map(|&f| self.prog.funs[f.idx()].defaults.iter().flatten().copied())).collect();
        for root in roots {
            for e in self.prog.descendants(root) {
                if let TExpr::Local(s) | TExpr::CallStatic(s, _) = self.prog.expr(e) {
                    if !found.contains(&s) {
                        found.push(s);
                    }
                }
            }
        }
        found
    }

    /// The lifted class `l` captures `captures`: a class nested in it, a member of it or of one of
    /// its members, reads those its body names from its own constructor parameters, after its
    /// outer instance, as `l` reads them from its own (scalac's `LambdaLift` reads them through
    /// the outer instances). A nested class takes what its body names and what the classes it
    /// makes take; each creation of one, or the parent call of a subclass, passes them, read in
    /// turn from the creator's own. An anonymous or local class inside `l` that makes one takes
    /// what it passes on after what it captures already.
    pub(super) fn capture_through_nested(&mut self, l: ClassId, captures: &[SymId]) {
        if captures.is_empty() {
            return;
        }
        let mut nested: Vec<ClassId> = Vec::new();
        let mut todo = vec![l];
        while let Some(k) = todo.pop() {
            // The classes its body defines, objects included, and the companions made for them.
            let mut inner: Vec<ClassId> = self.syms.class(k).nested.values().copied().collect();
            let (file, def) = (self.syms.class(k).file, self.syms.class(k).def);
            if let Some(d) = def {
                if let DefKind::Class(cls) = &self.ast(file).def(d).kind {
                    for st in &cls.body {
                        if let ast::Stmt::Def(nd) = *st {
                            inner.extend(self.def_classes.get(file.0 as usize, &nd).copied());
                        }
                    }
                }
            }
            inner.extend(inner.clone().into_iter().filter_map(|n| self.syms.class(n).companion));
            // The cases of an enum whose companion `k` is, its values' among them.
            if let Some(e) = self.syms.class(k).companion.filter(|&e| self.syms.class(e).kind == ClassKind::Enum) {
                inner.extend(self.syms.class(e).children.iter().copied().filter(|&case| self.syms.class(case).owner == Owner::Class(k)));
            }
            inner.sort();
            inner.dedup();
            for n in inner {
                if !nested.contains(&n) {
                    todo.push(n);
                    nested.push(n);
                }
            }
        }
        nested.retain(|&n| self.outer_class(n).is_some() && self.prog_index.class(&self.prog, n).is_some());
        if nested.is_empty() {
            return;
        }
        // The classes that take part: `l`, the nested ones, and the lifted ones inside `l` that
        // the walk meets a creation of, each with what it captures already.
        let mut parts: Vec<(ClassId, Part, Vec<SymId>)> = vec![(l, Part::Root, Vec::new())];
        parts.extend(nested.iter().map(|&n| (n, Part::Nested, Vec::new())));
        let mut names: Vec<Vec<SymId>> = Vec::new();
        let mut makes: Vec<Vec<usize>> = Vec::new();
        let mut news: Vec<(TExprId, usize)> = Vec::new();
        let mut parents: Vec<(usize, usize)> = Vec::new();
        let mut i = 0;
        while i < parts.len() {
            names.push(Vec::new());
            makes.push(Vec::new());
            let k = parts[i].0;
            let Some(index) = self.prog_index.class(&self.prog, k) else {
                i += 1;
                continue;
            };
            let tc = self.prog.classes[index].clone();
            // A companion's walk takes its class's defaults, whose getters it holds.
            let held: Vec<SymId> = self.companion_default_reads(k).into_iter().filter(|s| captures.contains(s)).collect();
            for s in held {
                if !names[i].contains(&s) {
                    names[i].push(s);
                }
            }
            for root in self.class_roots(std::slice::from_ref(&tc)) {
                let found: Vec<TExprId> = self.prog.descendants(root).collect();
                for e in found {
                    match self.prog.expr(e) {
                        TExpr::Local(s) | TExpr::CallStatic(s, _) if captures.contains(&s) => {
                            if !names[i].contains(&s) {
                                names[i].push(s);
                            }
                        }
                        creation @ (TExpr::New(..) | TExpr::NewVia(..)) => {
                            // A creation through a second constructor is its class's.
                            let m = match creation {
                                TExpr::New(m, _) => m,
                                TExpr::NewVia(s, _) => match self.syms.sym(s).owner {
                                    Owner::Class(m) => m,
                                    _ => continue,
                                },
                                _ => continue,
                            };
                            let made = match parts.iter().position(|p| p.0 == m) {
                                Some(made) => made,
                                None if m != l && self.syms.class(m).owner == Owner::Local && self.lifted_inside(m, l) && self.prog_index.class(&self.prog, m).is_some() => {
                                    let anon = self.syms.class(m).kind == ClassKind::Anon;
                                    let has = self.anon_captures.get(&m).cloned().unwrap_or_default();
                                    parts.push((m, Part::Lifted { anon }, has));
                                    parts.len() - 1
                                }
                                None => continue,
                            };
                            if made == 0 {
                                continue;
                            }
                            news.push((e, made));
                            makes[i].push(made);
                            // An anonymous class's parent arguments are evaluated where it is made
                            // (`tir::parent_call_at_creation`).
                            if crate::tir::parent_call_at_creation(&self.syms, &self.types, m) {
                                if let Some(sup) = self.syms.class(m).superclass.and_then(|s| parts.iter().position(|p| p.0 == s && p.1 == Part::Nested)) {
                                    makes[i].push(sup);
                                }
                            }
                        }
                        _ => {}
                    }
                }
            }
            if i > 0 && tc.parent_args.is_some() {
                if let Some(sup) = self.syms.class(k).superclass.and_then(|s| parts.iter().position(|p| p.0 == s)).filter(|&s| s > 0) {
                    parents.push((i, sup));
                    if !crate::tir::parent_call_at_creation(&self.syms, &self.types, k) {
                        makes[i].push(sup);
                    }
                }
            }
            i += 1;
        }
        // What each takes: what its body names, and what the classes it makes take that it
        // does not hold already, to the fixpoint.
        let mut needed: Vec<Vec<SymId>> = names.iter().enumerate().map(|(i, n)| if parts[i].1 == Part::Nested { n.clone() } else { Vec::new() }).collect();
        loop {
            let mut grew = false;
            for at in 1..parts.len() {
                for made in makes[at].clone() {
                    let extra: Vec<SymId> = needed[made].iter().copied().filter(|s| !parts[made].2.contains(s)).collect();
                    for s in extra {
                        if !needed[at].contains(&s) {
                            needed[at].push(s);
                            grew = true;
                        }
                    }
                }
            }
            if !grew {
                break;
            }
        }
        // What each takes anew, in the order `l` takes them.
        let taken: Vec<Vec<SymId>> =
            (0..parts.len()).map(|i| captures.iter().copied().filter(|s| i > 0 && needed[i].contains(s) && !parts[i].2.contains(s)).collect()).collect();
        // Where each one's new parameters stand: after the outer instance of a nested class,
        // after the captures of a lifted one.
        let before: Vec<usize> = parts.iter().map(|p| if p.1 == Part::Nested { 1 } else { p.2.len() }).collect();
        for (at, (k, part, has)) in parts.iter().enumerate() {
            let n = taken[at].len();
            if n == 0 {
                continue;
            }
            let all: Vec<SymId> = has.iter().chain(&taken[at]).copied().collect();
            self.anon_captures.insert(*k, all);
            let part = *part;
            if let Some(tc) = self.checked_class_mut(*k) {
                let after = before[at].min(tc.ctor_params.len());
                tc.ctor_params.splice(after..after, taken[at].iter().copied());
                tc.ctor_defaults.splice(after..after, std::iter::repeat(None).take(n));
                if part != (Part::Lifted { anon: true }) {
                    tc.captures += n;
                }
            }
            self.ctors_take_captures(*k, before[at], &taken[at]);
        }
        // The parent calls: in the subclass's constructor, or for an anonymous class where it
        // is made.
        for &(at, sup) in &parents {
            if taken[sup].is_empty() {
                continue;
            }
            let k = parts[at].0;
            let Some(args) = self.checked_class_mut(k).and_then(|tc| tc.parent_args) else { continue };
            let items = self.with_captures_at(args, before[sup], &taken[sup]);
            self.replace_parent_args(k, items);
            if let Some(call) = self.anon_parent_args.get_mut(&k) {
                call.args = items;
            }
        }
        for (e, made) in news {
            let (m, via, args) = match self.prog.expr(e) {
                TExpr::New(m, args) => (m, None, args),
                TExpr::NewVia(s, args) => (parts[made].0, Some(s), args),
                _ => continue,
            };
            let items = match parts[made].1 {
                Part::Lifted { anon: true } if crate::tir::parent_call_at_creation(&self.syms, &self.types, m) => {
                    let Some(index) = self.prog_index.class(&self.prog, m) else { continue };
                    let parent: Vec<TExprId> = self.prog.classes[index].parent_args.map_or(Vec::new(), |p| self.prog.expr_list(p).to_vec());
                    let old = self.prog.expr_list(args).to_vec();
                    let own = before[made].min(old.len());
                    if taken[made].is_empty() && old.len() - own == parent.len() && old[own..] == parent[..] {
                        continue;
                    }
                    let mut items = old[..own].to_vec();
                    items.extend(taken[made].iter().map(|&s| self.prog.add(TExpr::Local(s))));
                    items.extend(parent);
                    self.prog.list(&items)
                }
                _ if taken[made].is_empty() => continue,
                _ => self.with_captures_at(args, before[made], &taken[made]),
            };
            self.prog.exprs[e.idx()] = match via {
                Some(s) => TExpr::NewVia(s, items),
                None => TExpr::New(m, items),
            };
        }
    }

    /// Whether the lifted class `c` is made inside the lifted class `l`, in its body or a
    /// nested class's.
    fn lifted_inside(&self, c: ClassId, l: ClassId) -> bool {
        self.anon_envs.get(&c).is_some_and(|env| env.frames.iter().any(|f| matches!(f, Frame::Class(k) | Frame::Ctor(k) if *k == l)))
    }

    /// The lifted class a class nested in it at any depth reads its captures from.
    fn lifted_owner(&self, c: ClassId) -> Option<ClassId> {
        let mut k = c;
        loop {
            let Owner::Class(o) = self.syms.class(k).owner else { return None };
            if self.anon_envs.contains_key(&o) {
                return Some(o);
            }
            k = o;
        }
    }

    /// The arguments `args` of a creation with the captures `taken` put in at `at`, after
    /// what the class takes there already, each read where the creation stands.
    fn with_captures_at(&mut self, args: ast::ListRef, at: usize, taken: &[SymId]) -> ast::ListRef {
        let mut items = self.prog.expr_list(args).to_vec();
        let reads: Vec<TExprId> = taken.iter().map(|&s| self.prog.add(TExpr::Local(s))).collect();
        let at = at.min(items.len());
        items.splice(at..at, reads);
        self.prog.list(&items)
    }

    /// `new Anon(captures)`, typed as the parents the class implements.
    pub(super) fn anon_instance(&mut self, c: ClassId) -> (TExprId, TypeId) {
        let captures = self.anon_captures.get(&c).cloned().unwrap_or_default();
        let selfs = self.enclosing_object_selfs();
        let mut args = self.capture_args(&captures, false, &selfs);
        let parent_call = self.anon_parent_args.get(&c).copied();
        if let Some(call) = parent_call {
            args.extend_from_slice(self.prog.expr_list(call.args));
        }
        let l = self.prog.list(&args);
        let parents = self.syms.class(c).parents.clone();
        let mut ty = match parents.split_first() {
            Some((&first, rest)) => rest.iter().fold(first, |acc, &p| self.types.inter(acc, p)),
            None => self.b.t_any_ref,
        };
        ty = self.class_bound(c, ty);
        let instance = self.prog.add(TExpr::New(c, l));
        match parent_call.filter(|call| !call.prelude.is_empty()) {
            Some(call) => (self.prog.add(TExpr::Block(call.prelude, instance)), ty),
            None => (instance, ty),
        }
    }

    /// dotty's `TypeOps.classBound` of the anonymous class `c` over the intersection `parents` of its
    /// parents (TypeOps.scala 422–459): each declaration neither private, a constructor nor a class
    /// (`isRefinable`), in the order written, refines it where it needs to (`addRefinement`): one
    /// whose information is strictly narrower than the inherited member's it matches (`suchThat(decl
    /// .matches(_))`: the alternative of the same parameters, polymorphic or overloaded alike), one no
    /// parent has where a parent derives from `Selectable`, and `apply` of a `PolyFunction`. Each
    /// refinement's information avoids the declarations left out (`avoid(decl.info, missingDecls)`):
    /// a nested class is its own class bound, a private alias what it stands for, a private value its
    /// type. The class's `this` is the refined type's own (`RecType.closeOver`).
    fn class_bound(&mut self, c: ClassId, parents: TypeId) -> TypeId {
        self.class_bound_avoiding(c, parents, &mut Vec::new())
    }

    fn class_bound_avoiding(&mut self, c: ClassId, parents: TypeId, open: &mut Vec<ClassId>) -> TypeId {
        if open.contains(&c) || open.len() > 8 {
            return parents;
        }
        open.push(c);
        let selectable = self.b.selectable.map_or(false, |s| self.base_type(parents, s).is_some());
        let poly_function = self.derives_from_poly_function(c);
        enum Decl {
            Alias(AliasId),
            Member(SymId),
        }
        let mut missing = Missing::default();
        let mut decls: Vec<(u32, Decl)> = Vec::new();
        let aliases: Vec<AliasId> = self.syms.class(c).type_aliases.values().copied().collect();
        for a in aliases {
            if self.private_alias(a) {
                missing.aliases.push(a);
                continue;
            }
            let at = self.syms.aliases[a.idx()].def.map_or(u32::MAX, |d| self.ast(self.syms.class(c).file).def(d).span.start);
            decls.push((at, Decl::Alias(a)));
        }
        missing.classes.extend(self.syms.class(c).nested.values().copied());
        let entries: Vec<SymId> = self.syms.class(c).members.values().copied().collect();
        for m in entries {
            let alts = self.syms.alternatives(m).map_or_else(|| vec![m], |a| a.to_vec());
            for alt in alts {
                let info = self.syms.sym(alt);
                if info.owner != Owner::Class(c) || info.name == crate::names::INIT {
                    continue;
                }
                if info.mods & crate::ast::mods::PRIVATE != 0 {
                    missing.terms.push(alt);
                    continue;
                }
                if let SymKind::Object(k) = info.kind {
                    missing.classes.push(k);
                }
                decls.push((info.span.start, Decl::Member(alt)));
            }
        }
        decls.sort_by_key(|&(at, ref d)| (at, matches!(d, Decl::Member(_))));
        let rec_this = self.types.mk(Type::RecThis(0));
        let mut ty = parents;
        for (_, decl) in decls {
            let r = match decl {
                Decl::Alias(a) => self.alias_refinement(c, a, parents, selectable, rec_this),
                Decl::Member(m) => self.member_refinement(c, m, parents, selectable, poly_function, rec_this),
            };
            if let Some(r) = r {
                let r = self.avoid_refinement(r, &missing, open);
                let r = self.types.refine(r);
                ty = self.types.mk(Type::Refined(ty, r));
            }
        }
        open.pop();
        if self.types.refers_to_rec(ty, 0) {
            self.types.mk(Type::Rec(ty))
        } else {
            ty
        }
    }

    /// Whether the class `c` derives from `scala.PolyFunction`, whose `apply` its refinement always
    /// carries (`isPolyFunctionApply`).
    fn derives_from_poly_function(&mut self, c: ClassId) -> bool {
        let bases: Vec<ClassId> = self.syms.class(c).base_types.iter().map(|&(b, _)| b).collect();
        bases.into_iter().any(|b| {
            let info = self.syms.class(b);
            matches!(info.owner, Owner::Package(p) if p == self.b.scala_pkg) && self.name_ref(info.name) == "PolyFunction"
        })
    }

    /// The refinement `r` with its information avoiding `missing` (`TypeOps.avoid`).
    fn avoid_refinement(&mut self, r: Refinement, missing: &Missing, open: &mut Vec<ClassId>) -> Refinement {
        if missing.is_empty() {
            return r;
        }
        match r {
            Refinement::Alias(n, x) => {
                let (lo, hi) = (self.avoid_missing(x, missing, -1, open, 0), self.avoid_missing(x, missing, 1, open, 0));
                if self.same_type(lo, hi) { Refinement::Alias(n, hi) } else { Refinement::Bounds(n, lo, hi) }
            }
            Refinement::Bounds(n, lo, hi) => Refinement::Bounds(n, self.avoid_missing(lo, missing, -1, open, 0), self.avoid_missing(hi, missing, 1, open, 0)),
            Refinement::Val(n, s, x) => Refinement::Val(n, s, self.avoid_missing(x, missing, 1, open, 0)),
            Refinement::Term(n, s, l) => {
                // The type parameters' bounds (two each), then the parameters' types, then the result.
                let items: Vec<TypeId> = self.types.items(l).to_vec();
                let k = 2 * self.sig_arc(s).tparams.len();
                let last = items.len().saturating_sub(1);
                let out: Vec<TypeId> = items
                    .iter()
                    .enumerate()
                    .map(|(i, &x)| {
                        let v = if i == last { 1 } else if i < k { if i % 2 == 0 { 1 } else { -1 } } else { -1 };
                        self.avoid_missing(x, missing, v, open, 0)
                    })
                    .collect();
                Refinement::Term(n, s, self.types.list(&out))
            }
        }
    }

    /// `t` approximated at the variance `v` of its position so that it names none of `missing`,
    /// as `TypeOps.avoid`'s `AvoidMap` approximates: a missing class by its class bound from above
    /// (`range(Nothing, classBound(info))`), `Nothing` from below; a missing alias by what it stands
    /// for; a missing value by its type. An argument of a class that cannot take the range is a
    /// wildcard of it.
    fn avoid_missing(&mut self, t: TypeId, missing: &Missing, v: i8, open: &mut Vec<ClassId>, depth: u32) -> TypeId {
        if depth > 24 {
            return t;
        }
        // A retained form first: what it is made over at this depth and its record's types as its parts (an alias's
        // arguments in an invariant place), the form over them.
        if self.semantic {
            if let Some((under, r)) = self.types.form_of(t) {
                return self.avoid_missing_form(t, missing, v, open, depth, under, r);
            }
        }
        // A missing class with its arguments and the prefix it is seen from.
        let missing_class = |w: &Self, t: TypeId| match w.types.get(t) {
            Type::Class(k, args) if missing.classes.contains(&k) => Some((k, args, None)),
            Type::Nested(p, inner) => match w.types.get(inner) {
                Type::Class(k, args) if missing.classes.contains(&k) => Some((k, args, Some(p))),
                _ => None,
            },
            _ => None,
        };
        if let Some((k, args, prefix)) = missing_class(self, t) {
            if v < 0 {
                return NOTHING;
            }
            let parents = self.syms.class(k).parents.clone();
            let parent = match parents.split_first() {
                Some((&first, rest)) => rest.iter().fold(first, |acc, &p| self.types.inter(acc, p)),
                None => self.b.t_any_ref,
            };
            let parent = self.avoid_missing(parent, missing, 1, open, depth + 1);
            let bound = self.class_bound_avoiding(k, parent, open);
            // The class bound is a lambda over the class's type parameters
            // (`HKTypeLambda.fromParams(cls.typeParams, raw)`), applied to the arguments of the
            // occurrence (`Hidden[String]` is `P[String]`), its info seen from the prefix.
            let subst: Subst = self.syms.class(k).tparams.iter().copied().zip(self.types.items(args).iter().copied()).collect();
            let bound = if subst.is_empty() { bound } else { self.types.subst(bound, &subst) };
            let bound = match prefix {
                Some(p) => self.outer_seen_from(bound, p, k),
                None => bound,
            };
            return self.avoid_missing(bound, missing, 1, open, depth + 1);
        }
        match self.types.get(t) {
            Type::Alias(a, args) if missing.aliases.contains(&a) => {
                if let Some(e) = self.alias_expansion(a, args) {
                    return self.avoid_missing(e, missing, v, open, depth + 1);
                }
            }
            Type::Decl(a) if missing.aliases.contains(&a) => {
                let rhs = self.syms.aliases[a.idx()].rhs;
                return self.avoid_missing(rhs, missing, v, open, depth + 1);
            }
            Type::Member(p, name) if matches!(self.types.get(p), Type::This(_) | Type::RecThis(_)) => {
                if let Some(&a) = missing.aliases.iter().find(|&&a| self.syms.aliases[a.idx()].name == name) {
                    let (rhs, bounds) = (self.syms.aliases[a.idx()].rhs, self.syms.aliases[a.idx()].bounds);
                    let x = match bounds {
                        Some((lo, hi)) => if v < 0 { lo } else { hi },
                        None => rhs,
                    };
                    return self.avoid_missing(x, missing, v, open, depth + 1);
                }
            }
            Type::Select(_, s) | Type::Term(s) if missing.terms.contains(&s) => {
                if v < 0 {
                    return NOTHING;
                }
                let ret = self.sig_of(s).ret;
                return self.avoid_missing(ret, missing, v, open, depth + 1);
            }
            _ => {}
        }
        if !self.mentions_missing(t, missing, 0) {
            return t;
        }
        if let Type::Class(k, args) = self.types.get(t) {
            let items: Vec<TypeId> = self.types.items(args).to_vec();
            self.unmade_read(k, items.len());
            let variances: Vec<i8> = self.syms.class(k).tparams.iter().map(|&p| self.syms.tparam(p).variance).collect();
            let out: Vec<TypeId> = items
                .iter()
                .enumerate()
                .map(|(i, &a)| match variances.get(i).copied().unwrap_or(0) {
                    0 => {
                        let (lo, hi) = (self.avoid_missing(a, missing, -1, open, depth + 1), self.avoid_missing(a, missing, 1, open, depth + 1));
                        if lo == hi { hi } else { self.types.bounded_wild(lo, hi) }
                    }
                    w => self.avoid_missing(a, missing, v * w, open, depth + 1),
                })
                .collect();
            return self.types.class(k, &out);
        }
        let types = self.types.clone();
        types.map_parts(t, &mut |x| self.avoid_missing(x, missing, v, open, depth + 1))
    }

    #[cold]
    #[inline(never)]
    fn avoid_missing_form(&mut self, t: TypeId, missing: &Missing, v: i8, open: &mut Vec<ClassId>, depth: u32, under: TypeId, r: crate::types::RetainId) -> TypeId {
        let types = self.types.clone();
        let nu = self.avoid_missing(under, missing, v, open, depth);
        let nr = types.map_retention(r, &mut |x| self.avoid_missing(x, missing, 0, open, depth + 1));
        types.form_over(t, under, r, nu, nr)
    }

    /// Whether `t` names one of `missing`.
    fn mentions_missing(&mut self, t: TypeId, missing: &Missing, depth: u32) -> bool {
        if depth > 24 {
            return false;
        }
        // A retained form first: its record's types as its parts, then what it is made over at this depth.
        if self.semantic {
            if let Some((under, r)) = self.types.form_of(t) {
                return self.mentions_missing_form(missing, depth, under, r);
            }
        }
        match self.types.get(t) {
            Type::Class(k, _) if missing.classes.contains(&k) => return true,
            Type::Alias(a, _) | Type::Decl(a) if missing.aliases.contains(&a) => return true,
            Type::Select(_, s) | Type::Term(s) if missing.terms.contains(&s) => return true,
            Type::Member(p, name) if matches!(self.types.get(p), Type::This(_) | Type::RecThis(_)) && missing.aliases.iter().any(|&a| self.syms.aliases[a.idx()].name == name) => return true,
            _ => {}
        }
        let types = self.types.clone();
        let mut parts = Vec::new();
        types.map_parts(t, &mut |x| {
            parts.push(x);
            x
        });
        parts.into_iter().any(|x| self.mentions_missing(x, missing, depth + 1))
    }

    #[cold]
    #[inline(never)]
    fn mentions_missing_form(&mut self, missing: &Missing, depth: u32, under: TypeId, r: crate::types::RetainId) -> bool {
        let parts = self.types.retention_types(r, false);
        parts.into_iter().any(|x| self.mentions_missing(x, missing, depth + 1)) || self.mentions_missing(under, missing, depth)
    }

    /// The refinement a type member of the anonymous class `c` adds to `parents`, if it needs one.
    fn alias_refinement(&mut self, c: ClassId, a: AliasId, parents: TypeId, selectable: bool, rec_this: TypeId) -> Option<Refinement> {
        self.complete_alias(a);
        let (name, rhs, tparams, bounds) = {
            let i = &self.syms.aliases[a.idx()];
            (i.name, i.rhs, i.tparams.clone(), i.bounds)
        };
        if bounds.is_none() && rhs == ERROR || !tparams.is_empty() && bounds.is_some() {
            return None;
        }
        let over = |t: &mut Self, x: TypeId| {
            let x = t.own_seen_from(x, rec_this, c);
            if tparams.is_empty() {
                return x;
            }
            let ps: Vec<TypeId> = tparams.iter().map(|&p| t.types.param(p)).collect();
            let l = t.types.list(&ps);
            t.types.mk(Type::Lambda(l, x))
        };
        // The declaration's information against the inherited one's: an alias is below bounds that
        // hold it and below an alias to the same type alone.
        let mark = self.snapshot();
        let needed = match (self.type_member(parents, name), bounds) {
            (None, _) => selectable,
            (Some(super::members::MemberInfo::Alias(t)), None) => !self.is_same(rhs, t),
            (Some(super::members::MemberInfo::Alias(_)), Some(_)) => false,
            (Some(super::members::MemberInfo::Bounds(lo, hi)), None) => {
                self.is_sub(lo, rhs) && self.is_sub(rhs, hi) && !(self.is_same(lo, rhs) && self.is_same(rhs, hi))
            }
            (Some(super::members::MemberInfo::Bounds(lo, hi)), Some((l, h))) => {
                self.is_sub(lo, l) && self.is_sub(h, hi) && !(self.is_sub(l, lo) && self.is_sub(hi, h))
            }
        };
        self.rollback(&mark);
        if !needed {
            return None;
        }
        Some(match bounds {
            None => Refinement::Alias(name, over(self, rhs)),
            Some((lo, hi)) => Refinement::Bounds(name, over(self, lo), over(self, hi)),
        })
    }

    /// The refinement a val, def, given or object of the anonymous class `c` (one alternative of an
    /// overloaded name) adds to `parents`, if it needs one: its full information against the
    /// inherited member's it matches, the type parameters renamed to the inherited ones'.
    fn member_refinement(&mut self, c: ClassId, m: SymId, parents: TypeId, selectable: bool, poly_function: bool, rec_this: TypeId) -> Option<Refinement> {
        let (name, kind) = {
            let i = self.syms.sym(m);
            (i.name, i.kind)
        };
        if !matches!(kind, SymKind::Val | SymKind::Def | SymKind::Given | SymKind::Object(_)) {
            return None;
        }
        let own = self.sig_arc(m);
        let own_ret = self.own_seen_from(own.ret, rec_this, c);
        let poly_apply = poly_function && name == crate::names::APPLY;
        let needed = poly_apply
            || match self.matching_inherited(c, m, &own, parents) {
                Some(narrower) => narrower,
                None => selectable,
            };
        if !needed {
            return None;
        }
        Some(if !matches!(kind, SymKind::Def) && own.clauses.is_empty() && own.tparams.is_empty() {
            Refinement::Val(name, m, own_ret)
        } else {
            let mut seen = (*own).clone();
            seen.ret = own_ret;
            for clause in &mut seen.clauses {
                for param in &mut clause.params {
                    param.ty = self.own_seen_from(param.ty, rec_this, c);
                }
            }
            Refinement::Term(name, m, self.sig_types(&seen))
        })
    }

    /// Of the parents' members named as `m`, the one `m` matches (dotty's `Denotation.matches`: the
    /// same type parameter count, clauses and parameter types once the type parameters are renamed),
    /// and whether `m`'s information is strictly narrower than its: `Some(false)` for one it does not
    /// narrow, `None` where nothing matches.
    fn matching_inherited(&mut self, c: ClassId, m: SymId, own: &MethodSig, parents: TypeId) -> Option<bool> {
        let name = self.syms.sym(m).name;
        let (set, _) = self.find_member(parents, name)?;
        let alts = self.syms.alternatives(set).map_or_else(|| vec![set], |a| a.to_vec());
        let shape = |sig: &MethodSig| (sig.tparams.len(), sig.clauses.iter().map(|c| c.params.len()).collect::<Vec<_>>());
        let this = self.this_prefix(c);
        for alt in alts {
            if self.is_private(alt) || alt == m {
                continue;
            }
            let theirs = self.sig_arc(alt);
            if shape(&theirs) != shape(own) {
                continue;
            }
            let subst = match self.syms.sym(alt).owner {
                Owner::Class(oc) => self.base_type(parents, oc).map_or_else(Vec::new, |bt| self.owner_subst(bt)),
                _ => Vec::new(),
            };
            let rename: Subst = own.tparams.iter().zip(&theirs.tparams).map(|(&x, &y)| (x, self.types.param(y))).collect();
            let mark = self.snapshot();
            let mut same = true;
            for (a, b) in own.clauses.iter().flat_map(|c| c.params.iter()).zip(theirs.clauses.iter().flat_map(|c| c.params.iter())) {
                let mine = self.types.subst(a.ty, &rename);
                let mine = self.as_seen_from(mine, this, c);
                let their = self.types.subst(b.ty, &subst);
                if !self.is_same(mine, their) {
                    same = false;
                    break;
                }
            }
            self.rollback(&mark);
            if !same {
                continue;
            }
            let mine = self.types.subst(own.ret, &rename);
            let mine = self.as_seen_from(mine, this, c);
            let their = self.types.subst(theirs.ret, &subst);
            let mark = self.snapshot();
            let narrower = self.is_sub(mine, their) && !self.is_sub(their, mine);
            self.rollback(&mark);
            return Some(narrower);
        }
        None
    }

    /// The trait with a single abstract method that a lambda of `arity` parameters is expected
    /// to implement, with that method and its signature as seen from the trait type. An open
    /// variable stands for the one such trait among its upper bounds (`List[Handler]` expected
    /// of `List(x => ...)`). The trait carries no evidence and its members leave exactly one
    /// method open, which takes `arity` plain parameters and no type parameters.
    pub fn sam_method(&mut self, t: TypeId, arity: usize) -> Option<(TypeId, SymId, Arc<MethodSig>, Subst)> {
        self.sam_method_of(t, Some(arity))
    }

    /// The trait's single abstract method as `sam_method` finds it, of one plain clause of
    /// `arity` parameters, or of any number but none where `arity` is `None`: what the expected
    /// type's `SAMType` adapts a method of its parameters to (dotty's eta-expansion to a SAM).
    pub fn sam_method_of(&mut self, t: TypeId, arity: Option<usize>) -> Option<(TypeId, SymId, Arc<MethodSig>, Subst)> {
        let t = self.deref_alias(t);
        if let Type::Var(v) = self.types.get(t) {
            let mut found = None;
            for u in self.tvars[v].upper.clone() {
                let u = self.deref(u);
                if matches!(self.types.get(u), Type::Class(..)) {
                    match (self.sam_method_of(u, arity), &found) {
                        (Some(sam), None) => found = Some(sam),
                        (Some(_), Some(_)) => return None,
                        (None, _) => {}
                    }
                }
            }
            return found;
        }
        let Type::Class(c, _) = self.types.get(t) else { return None };
        self.complete_class(c);
        let function_like = self.is_function_class(c)
            || self.is_partial_function(c)
            || Some(c) == self.b.sub_evidence
            || Some(c) == self.b.eq_evidence;
        // A trait, or an abstract class with a constructor that takes nothing, as Scala's SAM
        // conversion has it (monocle's `Index.apply` is a lambda where an `Index` is expected).
        let info = self.syms.class(c);
        let abstract_class = info.kind == ClassKind::Class && info.mods & crate::ast::mods::ABSTRACT != 0 && info.ctor.iter().all(|cl| cl.params.is_empty());
        if function_like || (info.kind != ClassKind::Trait && !abstract_class) {
            return None;
        }
        let bases: Vec<ClassId> = self.syms.class(c).base_types.iter().map(|&(b, _)| b).collect();
        if bases.iter().any(|&b| self.has_evidence_traits(b) || !self.syms.class(b).ctor.is_empty()) {
            return None;
        }
        let mut open: Option<SymId> = None;
        let mut seen: Vec<crate::intern::Name> = Vec::new();
        for &b in &bases {
            let members = self.syms.class(b).member_order.clone();
            for m in members {
                let name = self.syms.sym(m).name;
                // An alternative of an overloaded name is open unless one with its parameters
                // implements it, or overrides it in a class before its own in the linearisation
                // (dotty's `abstractTermMembers`, member denotations merged by signature: a
                // `Conversion`'s `apply` hides `Function1`'s, which a subclass's overload of
                // `apply` makes an alternative); the others of its name say nothing about it.
                if self.syms.sym(m).alternative {
                    if self.is_abstract_member(m) && !self.alternative_is_implemented(c, m) && !self.alternative_is_overridden(c, m) {
                        if open.is_some() {
                            return None;
                        }
                        open = Some(m);
                    }
                    continue;
                }
                if seen.contains(&name) {
                    continue;
                }
                seen.push(name);
                // The first declaration in linearisation order decides; a concrete one closes the name.
                let implemented = bases.iter().any(|&other| {
                    let member = self.syms.class(other).members.get(&name).copied();
                    member.is_some_and(|s| !self.is_abstract_member(s))
                });
                if implemented || !self.is_abstract_member(m) || self.implemented_by_any(m) {
                    continue;
                }
                if open.is_some() {
                    return None;
                }
                open = Some(m);
            }
        }
        let m = open?;
        if self.syms.sym(m).kind != SymKind::Def || self.syms.sym(m).is_extension {
            return None;
        }
        let sig = self.sig_arc(m);
        let fits = sig.tparams.is_empty()
            && sig.clauses.len() == 1
            && !sig.clauses[0].is_using
            && arity.map_or(!sig.clauses[0].params.is_empty(), |n| sig.clauses[0].params.len() == n);
        if !fits {
            return None;
        }
        let t = self.approx_sam_wildcards(t, c, m);
        let (_, owner_ty) = self.find_member(t, self.syms.sym(m).name)?;
        let subst = self.owner_subst(owner_ty);
        Some((t, m, sig, subst))
    }

    /// scalac's `SAMType.samParent`: a wildcard argument of the expected trait becomes its lower
    /// bound when its parameter occurs only contravariantly in the method, else its upper one,
    /// so that `Function[? >: String, ? <: Int]` is implemented as a `Function[String, Int]`.
    fn approx_sam_wildcards(&mut self, t: TypeId, c: ClassId, m: SymId) -> TypeId {
        let Type::Class(_, args) = self.types.get(t) else { return t };
        let args = self.types.items(args).to_vec();
        if !args.iter().any(|&a| self.types.is_wild(a)) {
            return t;
        }
        self.settle_class(c);
        let tparams = self.syms.class(c).tparams.clone();
        let own: Vec<TypeId> = tparams.iter().map(|&p| self.types.param(p)).collect();
        let generic = self.types.class(c, &own);
        let Some((_, owner_ty)) = self.find_member(generic, self.syms.sym(m).name) else { return t };
        let subst = self.owner_subst(owner_ty);
        let sig = self.sig_arc(m);
        let mut variances = Vec::new();
        for p in &sig.clauses[0].params {
            let ty = self.types.subst(p.ty, &subst);
            self.collect_param_variances(ty, -1, &mut variances);
        }
        let ret = self.types.subst(sig.ret, &subst);
        self.collect_param_variances(ret, 1, &mut variances);
        let approx: Vec<TypeId> = args
            .iter()
            .zip(&tparams)
            .map(|(&a, p)| match self.types.wild_bounds(a) {
                Some((lo, hi)) => match variances.iter().find(|(q, _)| q == p) {
                    Some((_, -1)) => lo,
                    _ => hi,
                },
                None => a,
            })
            .collect();
        self.types.class(c, &approx)
    }

    /// The type parameters of `t` with the variance each occurs with: `1` or `-1` when every
    /// occurrence agrees, `0` otherwise.
    fn collect_param_variances(&mut self, t: TypeId, sign: i8, out: &mut Vec<(TParamId, i8)>) {
        let t = self.deref_alias(t);
        // A retained form first: its record's types each at its own variance (`form_parts_at`), then what it is made
        // over.
        if self.semantic {
            if let Some((under, r)) = self.types.form_of(t) {
                return self.collect_param_variances_form(t, sign, out, under, r);
            }
        }
        match self.types.get(t) {
            Type::Param(p) => match out.iter_mut().find(|(q, _)| *q == p) {
                Some((_, s)) if *s != sign => *s = 0,
                Some(_) => {}
                None => out.push((p, sign)),
            },
            Type::Class(k, args) => {
                self.settle_class(k);
                let items = self.types.items(args).to_vec();
                self.unmade_read(k, items.len());
                for (i, a) in items.into_iter().enumerate() {
                    let v = self.syms.class(k).tparams.get(i).map_or(0, |&q| self.syms.tparam(q).variance);
                    self.collect_param_variances(a, sign * v, out);
                }
            }
            Type::Union(a, b, _) | Type::Inter(a, b) => {
                self.collect_param_variances(a, sign, out);
                self.collect_param_variances(b, sign, out);
            }
            _ => {}
        }
    }

    #[cold]
    #[inline(never)]
    fn collect_param_variances_form(&mut self, t: TypeId, sign: i8, out: &mut Vec<(TParamId, i8)>, under: TypeId, r: crate::types::RetainId) {
        let types = self.types.clone();
        types.in_pass(&[super::FORM_PARAM_VARIANCES, sign as u32], t, || {
            for (x, w) in self.form_parts_at(r) {
                self.collect_param_variances(x, sign * w, out);
            }
            self.collect_param_variances(under, sign, out);
            0
        });
    }

    /// Whether an ancestor of `c`, or `c` itself, has a concrete method with the parameters of
    /// the abstract alternative `m`.
    fn alternative_is_implemented(&mut self, c: ClassId, m: SymId) -> bool {
        let name = self.syms.sym(m).name;
        let bases: Vec<(ClassId, TypeId)> = self.met_base_types(c);
        let Owner::Class(mc) = self.syms.sym(m).owner else { return false };
        let Some(&(_, m_owner)) = bases.iter().find(|&&(b, _)| b == mc) else { return false };
        for &(b, _) in &bases {
            let mut k = 0;
            while let Some(s) = self.own_alternative(b, name, k) {
                k += 1;
                if s != m && !self.is_abstract_member(s) && self.same_parameters(c, &bases, s, m, m_owner) {
                    return true;
                }
            }
        }
        false
    }

    /// Whether a member with the parameters of the alternative `m` is declared in a class before
    /// `m`'s own in `c`'s linearisation, which hides it from `c`'s members.
    fn alternative_is_overridden(&mut self, c: ClassId, m: SymId) -> bool {
        let name = self.syms.sym(m).name;
        let bases: Vec<(ClassId, TypeId)> = self.syms.class(c).base_types.clone();
        let Owner::Class(mc) = self.syms.sym(m).owner else { return false };
        let Some(at) = bases.iter().position(|&(b, _)| b == mc) else { return false };
        let m_owner = bases[at].1;
        for &(b, _) in &bases[..at] {
            let mut k = 0;
            while let Some(s) = self.own_alternative(b, name, k) {
                k += 1;
                if s != m && self.syms.sym(s).kind == SymKind::Def && self.same_parameters(c, &bases, s, m, m_owner) {
                    return true;
                }
            }
        }
        false
    }

    /// A lambda where a trait with a single abstract method is expected implements that method
    /// in an anonymous class, as scalac's SAM conversion does.
    pub fn sam_lambda(
        &mut self,
        trait_ty: TypeId,
        method: SymId,
        sig: Arc<MethodSig>,
        subst: Subst,
        params: &[ast::LambdaParam],
        body: ast::ExprId,
        span: Span,
    ) -> (TExprId, TypeId) {
        let stored = self.stores_classes();
        if self.checks_inline_definition() && !stored {
            self.note_held(HeldForm::SamLambda);
            return (self.prog.add(TExpr::Unit), trait_ty);
        }
        let file = self.env.file;
        // A product's SAM class takes the name and the place its producer gave it.
        let recorded = self.cur_ast().reader.as_deref().and_then(|r| r.sam_classes.get(&body).cloned());
        let name = match &recorded {
            Some((n, ..)) if !stored => self.interner.intern(n),
            _ => self.class_name_at(span, stored),
        };
        let c = self.syms.new_class(name, ClassKind::Anon, mods::FINAL, Owner::Local, file, None, span);
        if let Some((_, source, offset)) = recorded.filter(|_| !stored) {
            self.loaded_mut().product_class_places.insert(c, (source, offset));
        }
        self.note_made_at(c, span, stored);
        self.set_anon_env(c, Arc::new(self.env.clone()));
        self.syms.class_mut(c).state().set(Completion::InProgress);
        self.set_parents(c, vec![(trait_ty, span)]);
        self.syms.class_mut(c).state().set(Completion::Done);
        self.class_done.insert(c, ());
        self.syms.check_cells.set(c.0, Completion::Done);

        let mname = self.syms.sym(method).name;
        let msym = self.syms.new_sym(mname, SymKind::Def, mods::OVERRIDE, Owner::Class(c), file, None, span);
        let mut param_syms = Vec::with_capacity(params.len());
        let mut param_sigs = Vec::with_capacity(params.len());
        // A declared parameter type takes every argument the method's parameter does.
        let mut declared_narrower = false;
        for (lp, p) in params.iter().zip(&sig.clauses[0].params) {
            // A repeated parameter `A*` is a `Seq[A]` in the body, a by-name `=> A` an `A` read
            // where the body reads it; the method keeps the forms it overrides.
            let seq = |t: &mut Self, elem: TypeId| match t.seq_class() {
                Some(c) => t.applied_class(c, &[elem]),
                None => ERROR,
            };
            let (ty, elem) = match lp.ty {
                Some(t) => {
                    let declared = self.resolve_type(t);
                    let offered = self.types.subst(p.ty, &subst);
                    let expected = if p.repeated { seq(self, offered) } else { offered };
                    let mark = self.snapshot();
                    // scalac takes no declared type for a by-name parameter.
                    if p.by_name || (!self.types.has_wild(expected) && expected != ERROR && declared != ERROR && !self.is_sub(expected, declared)) {
                        self.rollback(&mark);
                        declared_narrower = true;
                    }
                    (declared, if p.repeated { offered } else { declared })
                }
                None => {
                    let t = self.types.subst(p.ty, &subst);
                    let t = self.solve_maximized_in(t);
                    (if p.repeated { seq(self, t) } else { t }, t)
                }
            };
            let s = self.new_local(lp.name, SymKind::Val, ty, lp.span);
            if p.by_name {
                self.syms.sym_mut(s).by_name = true;
            }
            param_syms.push(s);
            param_sigs.push(ParamSig { name: lp.name, ty: elem, by_name: p.by_name, repeated: p.repeated, has_default: false, sym: s });
        }
        let ret = self.types.subst(sig.ret, &subst);
        // A result that depends on the method's parameter (`TypeTest.unapply(x: S): Option[x.type
        // & T]`) depends on the lambda's own parameter here, which stands for it.
        let ret = self.sam_dependent_ret(ret, &sig.clauses[0].params, &param_syms);
        if declared_narrower {
            let param_tys: Vec<TypeId> = param_sigs.iter().map(|p| p.ty).collect();
            let found = self.fun_type(&param_tys, ret);
            let msg = super::expr::mismatch_message(&self.show(found), &self.show(trait_ty), &Default::default());
            self.error(span, msg);
        }
        if self.as_context_function(ret).is_some() {
            let msg = format!(
                "Implementation restriction: cannot convert this expression to `{}` because its result type `{}` is a contextual function type.",
                self.show(trait_ty),
                self.show(ret)
            );
            self.error(span, msg);
        }
        let msig = Arc::new(MethodSig {
            tparams: Vec::new(),
            clauses: vec![ClauseSig { params: param_sigs, is_using: false, is_implicit: false }],
            ret,
            declared: crate::tir::NO_TYPE,
        });
        {
            let mut s = self.syms.sym_mut(msym);
            s.sig = Some(msig);
            s.state().set(Completion::Done);
        }
        self.syms.add_member(c, msym);
        self.name_like(msym, method);
        if self.syms.sym(method).alternative {
            self.push_override(msym, method);
        }

        let first_expr = self.prog.exprs.len();
        let pending = self.attempts.pending_len();
        self.env.frames.push(Frame::Class(c));
        self.push_scope();
        for (lp, &s) in params.iter().zip(&param_syms) {
            self.bind_local(lp.name, s);
        }
        self.sam_classes.insert(c, ());
        let tb = match self.concrete_expected(Some(ret)) {
            Some(r) => self.check_expr(body, r),
            None => {
                let (tb, ty) = self.type_expr(body, Some(ret));
                self.adapt(tb, ty, ret, span)
            }
        };
        self.pop_scope();
        self.env.frames.pop();
        // Published once pushed, as a checked class is: its plain inline calls are kept for the
        // inlining phase first, its captures read off the method's nodes as typed, the calls'
        // arguments among them, and completed after the phase (`settle_lifted_captures`).
        let file = self.env.file;
        self.end_unit(pending, file);
        self.sam_class_body(c, msym, param_syms, tb, first_expr)
    }

    /// The body of the SAM class `c`, whose one method `msym` over `param_syms` is `body`, and
    /// its instance; `first_expr` is where the body's expressions start, for its captures.
    fn sam_class_body(&mut self, c: ClassId, msym: SymId, param_syms: Vec<SymId>, body: TExprId, first_expr: usize) -> (TExprId, TypeId) {
        let f = self.prog.add_fun(TFun {
            sym: msym,
            defaults: vec![None; param_syms.len()],
            params: param_syms,
            body: Some(body),
            body_unconsuming: false,
            captures: 0,
            lifted: false,
        });
        self.fun_of_sym.insert(msym, f);
        let tclass = TClass {
            java_enum: None,
            parent_via: None,
            ctors: Vec::new(),
            id: c,
            ctor_defaults: Vec::new(),
            ctor_params: Vec::new(),
            captures: 0,
            parent_args: None,
            parent_prelude: ast::ListRef::EMPTY,
            synthesized: 0,
            retracted_unapply: false,
            lists: None,
            init: self.parent_inits(c, &mut Vec::new()),
            methods: vec![f],
            bridges: Vec::new(),
            super_accessors: Vec::new(),
            deferred_givens: Vec::new(),
        };
        self.push_class_body(tclass);
        // A local trait's members that read the block are forwarded to with what they read.
        self.add_trait_forwarders(c);
        let mut captures = self.captured_by(c, first_expr);
        self.add_accessor_captures(c, &mut captures);
        if let Some(tc) = self.checked_class_mut(c) {
            tc.ctor_defaults = vec![None; captures.len()];
            tc.ctor_params = captures.clone();
            tc.captures = captures.len();
        }
        self.anon_captures.insert(c, captures);
        self.anon_instance(c)
    }

    /// An instance of the SAM trait `trait_ty` whose method is a body the compiler types itself:
    /// the class and the method made as `sam_lambda` makes them, the method's parameters as the
    /// trait's signature has them, and `body` given the parameter symbols. None where the trait
    /// has no single abstract method of `arity` parameters.
    pub(super) fn sam_instance_typed(
        &mut self,
        trait_ty: TypeId,
        arity: usize,
        span: Span,
        body: impl FnOnce(&mut Self, &[(SymId, TypeId)]) -> TExprId,
    ) -> Option<(TExprId, TypeId)> {
        self.sam_instance_with_types(trait_ty, arity, span, &[], body)
    }

    /// `sam_instance_typed` whose class defines the type aliases `types` too, which its
    /// instance's type refines the trait with (`anon_instance`): `Synthesizer.anonymousMirror`'s
    /// `type MirroredMonoType`.
    pub(super) fn sam_instance_with_types(
        &mut self,
        trait_ty: TypeId,
        arity: usize,
        span: Span,
        types: &[(crate::intern::Name, TypeId)],
        body: impl FnOnce(&mut Self, &[(SymId, TypeId)]) -> TExprId,
    ) -> Option<(TExprId, TypeId)> {
        let (trait_ty, method, sig, subst) = self.sam_method(trait_ty, arity)?;
        let stored = self.stores_classes();
        if self.checks_inline_definition() && !stored {
            self.note_held(HeldForm::SamLambda);
            return Some((self.prog.add(TExpr::Unit), trait_ty));
        }
        let file = self.env.file;
        let name = self.class_name_at(span, stored);
        let c = self.syms.new_class(name, ClassKind::Anon, mods::FINAL, Owner::Local, file, None, span);
        self.note_made_at(c, span, stored);
        self.set_anon_env(c, Arc::new(self.env.clone()));
        self.syms.class_mut(c).state().set(Completion::InProgress);
        // `Synthesizer.anonymousMirror`'s class extends `Object` and `java.io.Serializable`
        // before the mirror's trait `SyntheticMembers.addMirrorSupport` adds.
        let serializable = (!types.is_empty()).then(|| self.java_serializable_class()).flatten().map(|s| (self.types.class(s, &[]), span));
        self.set_parents(c, serializable.into_iter().chain(std::iter::once((trait_ty, span))).collect());
        self.syms.class_mut(c).state().set(Completion::Done);
        self.class_done.insert(c, ());
        self.syms.check_cells.set(c.0, Completion::Done);
        for &(alias, rhs) in types {
            let a = AliasId(self.syms.aliases.len() as u32);
            self.syms.aliases.push(AliasInfo { upper_through_alias: false, unchecked_override: false, name: alias, owner: Owner::Class(c), file, def: None, tparams: Vec::new(), rhs, bounds: None, deprecated: false, js: false, declared_rhs: crate::tir::NO_TYPE, exported: false, completion_noted: false });
            self.syms.alias_cells.set(a.0, Completion::Done);
            let mut info = self.syms.class_mut(c);
            let old = info.type_aliases.insert(alias, a);
            info.order_alias(old, a);
        }

        let mname = self.syms.sym(method).name;
        let msym = self.syms.new_sym(mname, SymKind::Def, mods::OVERRIDE, Owner::Class(c), file, None, span);
        let mut params = Vec::with_capacity(arity);
        let mut param_sigs = Vec::with_capacity(arity);
        // A parameter or a result that names a type member the class defines is that member's
        // type here (`ordinal`'s and `fromProduct`'s `MirroredMonoType` in
        // `Synthesizer.anonymousMirror`'s class), not the trait's own.
        let own_member = |t: &Self, ty: TypeId| match t.types.get(ty) {
            Type::Member(_, n) => types.iter().find(|&&(m, _)| m == n).map_or(ty, |&(_, rhs)| rhs),
            Type::Decl(a) => types.iter().find(|&&(m, _)| m == t.syms.aliases[a.idx()].name).map_or(ty, |&(_, rhs)| rhs),
            _ => ty,
        };
        for p in &sig.clauses[0].params {
            let ty = self.types.subst(p.ty, &subst);
            let ty = self.solve_maximized_in(ty);
            let ty = own_member(self, ty);
            let s = self.new_local(p.name, SymKind::Val, ty, span);
            params.push((s, ty));
            param_sigs.push(ParamSig { name: p.name, ty, by_name: false, repeated: false, has_default: false, sym: s });
        }
        let ret = self.types.subst(sig.ret, &subst);
        let param_syms: Vec<SymId> = params.iter().map(|&(s, _)| s).collect();
        let ret = self.sam_dependent_ret(ret, &sig.clauses[0].params, &param_syms);
        let ret = own_member(self, ret);
        let msig = Arc::new(MethodSig {
            tparams: Vec::new(),
            clauses: vec![ClauseSig { params: param_sigs, is_using: false, is_implicit: false }],
            ret,
            declared: crate::tir::NO_TYPE,
        });
        {
            let mut s = self.syms.sym_mut(msym);
            s.sig = Some(msig);
            s.state().set(Completion::Done);
        }
        self.syms.add_member(c, msym);
        self.name_like(msym, method);
        if self.syms.sym(method).alternative {
            self.push_override(msym, method);
        }

        let first_expr = self.prog.exprs.len();
        self.env.frames.push(Frame::Class(c));
        self.push_scope();
        // A class that defines type members is no closure's (a SAM type has no abstract type
        // member to fix): written as the class it is (`Synthesizer.anonymousMirror`).
        if types.is_empty() {
            self.sam_classes.insert(c, ());
        }
        let tb = body(self, &params);
        self.pop_scope();
        self.env.frames.pop();
        Some(self.sam_class_body(c, msym, param_syms, tb, first_expr))
    }

    /// The SAM method's result type with the paths of the trait method's parameters replaced by
    /// the implementing method's own (`x.type & T` of `unapply(x: S)` over the new `x`).
    fn sam_dependent_ret(&mut self, ret: TypeId, params: &[ParamSig], syms: &[SymId]) -> TypeId {
        if !self.types.has_paths(ret) {
            return ret;
        }
        let terms: Vec<(SymId, TypeId)> = params.iter().zip(syms).map(|(p, &s)| (p.sym, self.types.mk(Type::Term(s)))).collect();
        self.subst_paths(ret, &terms)
    }

    /// A class body checked, into the program's classes, or kept with the record of the stored
    /// body that makes it (`keep_stored_class`).
    pub(super) fn push_class_body(&mut self, mut tclass: TClass) {
        // The proxies of the block's values made for the traits nested in it (`proxies.rs`).
        if !self.pending_held.is_empty() {
            if let Some(fs) = self.pending_held.remove(&tclass.id) {
                tclass.methods.extend(fs);
            }
        }
        if let Err(tclass) = self.keep_stored_class(tclass) {
            let id = self.prog.classes.push(tclass);
            self.note_nested_in_check(id);
            // A local class and those its body defines are settled in place once their block knows
            // what they capture (`settle_local_class`): no publication registers them before
            // (`settling_classes`).
            if self.forked && self.tclass_settling_scopes > 0 && self.prog.classes.is_own(id) {
                self.tclasses_settling.push(id);
            }
        }
    }

    /// A function value where a trait with a single abstract method is expected, the shape an
    /// eta-expansion takes there (`cache.computeIfAbsent(key, parse)` against the JDK's
    /// `Function`): an anonymous class whose method applies the function, held in a local of
    /// the enclosing block so that the class captures it.
    pub fn sam_from_function(
        &mut self,
        trait_ty: TypeId,
        method: SymId,
        sig: Arc<MethodSig>,
        subst: Subst,
        f: TExprId,
        f_ty: TypeId,
        span: Span,
    ) -> (TExprId, TypeId) {
        let stored = self.stores_classes();
        if self.checks_inline_definition() && !stored {
            self.note_held(HeldForm::SamLambda);
            return (self.prog.add(TExpr::Unit), trait_ty);
        }
        let file = self.env.file;
        self.push_scope();
        let fsym = self.indexed_local("sam", span.start, f_ty, span);
        self.bind_local(self.syms.sym(fsym).name, fsym);
        let name = self.class_name_at(span, stored);
        let c = self.syms.new_class(name, ClassKind::Anon, mods::FINAL, Owner::Local, file, None, span);
        self.note_made_at(c, span, stored);
        self.set_anon_env(c, Arc::new(self.env.clone()));
        self.syms.class_mut(c).state().set(Completion::InProgress);
        self.set_parents(c, vec![(trait_ty, span)]);
        self.syms.class_mut(c).state().set(Completion::Done);
        self.class_done.insert(c, ());
        self.syms.check_cells.set(c.0, Completion::Done);

        let mname = self.syms.sym(method).name;
        let msym = self.syms.new_sym(mname, SymKind::Def, mods::OVERRIDE, Owner::Class(c), file, None, span);
        let mut param_syms = Vec::with_capacity(sig.clauses[0].params.len());
        let mut param_sigs = Vec::with_capacity(sig.clauses[0].params.len());
        for (i, p) in sig.clauses[0].params.iter().enumerate() {
            let ty = self.types.subst(p.ty, &subst);
            let ty = self.solve_maximized_in(ty);
            let s = self.indexed_local("p", i as u32, ty, span);
            if p.by_name {
                self.syms.sym_mut(s).by_name = true;
            }
            param_syms.push(s);
            param_sigs.push(ParamSig { name: p.name, ty, by_name: p.by_name, repeated: false, has_default: false, sym: s });
        }
        // A by-name parameter is passed on as the thunk where the function takes one, and
        // evaluated for it where it takes the value.
        let fn_params = self.as_function(f_ty).map(|(ps, _)| ps).unwrap_or_default();
        let thunk_taken: Vec<bool> =
            (0..param_syms.len()).map(|i| fn_params.get(i).map_or(false, |&t| self.b.by_name.is_some() && self.by_name_arg(t).is_some())).collect();
        let ret = self.types.subst(sig.ret, &subst);
        if self.as_context_function(ret).is_some() {
            let msg = format!(
                "Implementation restriction: cannot convert this expression to `{}` because its result type `{}` is a contextual function type.",
                self.show(trait_ty),
                self.show(ret)
            );
            self.error(span, msg);
        }
        let msig = Arc::new(MethodSig {
            tparams: Vec::new(),
            clauses: vec![ClauseSig { params: param_sigs, is_using: false, is_implicit: false }],
            ret,
            declared: crate::tir::NO_TYPE,
        });
        {
            let mut s = self.syms.sym_mut(msym);
            s.sig = Some(msig);
            s.state().set(Completion::Done);
        }
        self.syms.add_member(c, msym);
        self.name_like(msym, method);
        if self.syms.sym(method).alternative {
            self.push_override(msym, method);
        }

        let first_expr = self.prog.exprs.len();
        self.env.frames.push(Frame::Class(c));
        self.sam_classes.insert(c, ());
        let fref = self.prog.add(TExpr::Local(fsym));
        let args: Vec<TExprId> = param_syms
            .iter()
            .zip(&thunk_taken)
            .map(|(&s, &thunk)| {
                let local = self.prog.add(TExpr::Local(s));
                if self.syms.sym(s).by_name && !thunk {
                    self.prog.add(TExpr::CallClosure(local, ast::ListRef::EMPTY))
                } else {
                    local
                }
            })
            .collect();
        let l = self.prog.list(&args);
        let mut body = self.prog.add(TExpr::CallClosure(fref, l));
        // The closure's own result type, widened to the method's where that is wider (`apply(x:
        // Int): Long` over an `Int => Int`): a backend unboxes the erased result to the closure's
        // kind and widens from there, as scalac's `(x: Int) => m(x)` does.
        if let Some((_, fret)) = self.as_function(f_ty) {
            self.prog.set_type(body, fret);
            body = self.widen_numeric(body, fret, ret).unwrap_or(body);
        }
        self.env.frames.pop();
        let (instance, ty) = self.sam_class_body(c, msym, param_syms, body, first_expr);
        self.pop_scope();
        let stmts = self.prog.stmts.push_slice(&[TStmt::Val(fsym, f)]);
        (self.prog.add(TExpr::Block(stmts, instance)), ty)
    }

    /// The receiver for a member of the class `c` in scope: `this`, or inside a lifted class
    /// (anonymous or local) nested in `c` the local that stands for the `this` of `c` there. A
    /// receiver in another form than a plain `this` is noted with its class (`this_stand_ins`): the
    /// one place that says a prefix is `c.this` (`is_this_stand_in`).
    pub fn this_ref(&mut self, c: ClassId) -> TExprId {
        let e = self.this_ref_made(c);
        if !matches!(self.prog.expr(e), TExpr::This) {
            let form = self.stand_in_form(e);
            self.this_stand_ins.insert(e, (c, form));
        }
        e
    }

    /// What the expression `e` names, as `this_stand_ins` keeps it.
    fn stand_in_form(&self, e: TExprId) -> super::StandIn {
        match self.prog.expr(e) {
            TExpr::Local(s) => super::StandIn::Local(s),
            TExpr::Module(k) => super::StandIn::Module(k),
            TExpr::CallMethod(_, s, _) => super::StandIn::Call(s),
            _ => super::StandIn::Other,
        }
    }

    /// Whether the receiver `e` is the `this` of the class `c`: a plain `this`, or a receiver `this_ref` made for it
    /// in another form and that the arena still holds in that form (`this_stand_ins`).
    pub(super) fn is_this_stand_in(&self, e: TExprId, c: ClassId) -> bool {
        if matches!(self.prog.expr(e), TExpr::This) {
            return true;
        }
        let form = self.stand_in_form(e);
        self.this_stand_ins.get(&e).is_some_and(|&(k, f)| k == c && f == form)
    }

    fn this_ref_made(&mut self, c: ClassId) -> TExprId {
        match self.inline_this(c) {
            Some((Some(proxy), _)) => {
                return match self.inline_arg(proxy) {
                    Some((receiver, _)) => receiver,
                    None => self.prog.add(TExpr::Local(proxy)),
                }
            }
            Some((None, _)) if self.syms.class(c).kind == ClassKind::Object => return self.prog.add(TExpr::Module(c)),
            _ => {}
        }
        // `O.this` where the constructor's outer parameter stands for it (`ctor_outer`: a
        // secondary constructor's body, a constructor default's getter in the companion's scope
        // inside `O`), whatever frame reaches it.
        if let Some((_, p)) = self.ctor_outer.filter(|&(o, _)| o == c) {
            return self.prog.add(TExpr::Local(p));
        }
        if let Some(e) = self.through_outer_accessor(c) {
            return e;
        }
        let mut through_anon = false;
        let mut depth = 0;
        for frame in self.env.frames.iter().rev() {
            if let Frame::Class(k) | Frame::Ctor(k) = frame {
                if *k == c {
                    break;
                }
                through_anon |= self.syms.class(*k).owner == Owner::Local || self.outer_class(*k).is_some();
                depth += 1;
            }
        }
        if through_anon {
            let sym = self.outer_this_sym(c);
            // The instance of a class around a block, read across a trait a class of the block
            // owns: the proxy that class holds (`proxies.rs`).
            if let Some(r) = self.held_holder_of_this(c) {
                return self.held_read(r, sym);
            }
            return self.prog.add(TExpr::Local(sym));
        }
        // `O.this` from a class nested in the object `O` is the module itself (a jar's
        // `Chunk.this.Tags` in `Chunk.Singleton`); a class lifted out of the object's own body
        // captured it above.
        if depth > 0 && self.syms.class(c).kind == ClassKind::Object && self.syms.class(c).local_module.is_none() {
            return self.prog.add(TExpr::Module(c));
        }
        // Typed as a written `this` is, so that the class the receiver stands for is read from
        // the tree (a macro's `Select(This(Some(C)), name)` of a member named alone).
        let e = self.prog.add(TExpr::This);
        let ty = self.syms.this_type(c);
        self.prog.set_type(e, ty);
        e
    }

    /// The enclosing class whose `this` holds a member declared by `c`: the innermost one that
    /// is `c` or derives from it (a trait's member named by symbol from the object that mixes
    /// the trait in), else `c` itself.
    pub fn holder_of(&mut self, c: ClassId) -> ClassId {
        let frames: Vec<ClassId> = self.env.frames.iter().rev().filter_map(|f| match f {
            Frame::Class(k) => Some(*k),
            _ => None,
        }).collect();
        for k in frames {
            if k == c || self.derives_from(k, c) {
                return k;
            }
        }
        c
    }

    /// The class that a class nested in a class holds the instance of: its constructor takes
    /// that instance first, as a captured `this`. A given's class of a class or trait instance
    /// is one, as scalac's `ExplicitOuter` gives it its outer.
    pub(super) fn outer_class(&self, c: ClassId) -> Option<ClassId> {
        let info = self.syms.class(c);
        let Owner::Class(o) = info.owner else { return None };
        // A Java class's static member class is static: it takes no outer (`cls.isStatic`). An
        // enum's case is a class of its companion, which an enum of a block or a class has an
        // instance of per run or per enclosing instance, and a class's enum is a class of it.
        (matches!(info.kind, ClassKind::Class | ClassKind::GivenImpl | ClassKind::EnumCase | ClassKind::Enum) && info.mods & mods::JAVA_STATIC == 0 && self.syms.class(o).kind != ClassKind::Object).then_some(o)
    }

    /// `C.this` from inside a class or trait nested in `C` whose instance does not hold it in a
    /// captured local: the inner one's outer accessor.
    #[cold]
    #[inline(never)]
    fn through_outer_accessor(&mut self, c: ClassId) -> Option<TExprId> {
        let inner = self.frame_inside(c)?;
        if self.enclosing_instance_class(inner) != Some(c) || self.only_local_frames_inside(inner) {
            return None;
        }
        let recv = self.this_ref(inner);
        let accessor = self.outer_accessor(inner);
        Some(self.prog.add(TExpr::CallMethod(recv, accessor, crate::ast::ListRef::EMPTY)))
    }

    /// The class frame directly inside the frame of `c`, when `c` encloses the code typed.
    fn frame_inside(&self, c: ClassId) -> Option<ClassId> {
        let mut inner = None;
        for frame in self.env.frames.iter().rev() {
            if let Frame::Class(k) | Frame::Ctor(k) = frame {
                if *k == c {
                    return inner;
                }
                inner = Some(*k);
            }
        }
        None
    }

    /// Whether the code typed stands in `c` itself or in local and anonymous classes of its
    /// body only, which capture the outer instance `c` holds; a trait holds none.
    fn only_local_frames_inside(&self, c: ClassId) -> bool {
        if self.syms.class(c).kind == ClassKind::Trait {
            return false;
        }
        for frame in self.env.frames.iter().rev() {
            if let Frame::Class(k) | Frame::Ctor(k) = frame {
                if *k == c {
                    return true;
                }
                if self.syms.class(*k).owner != Owner::Local {
                    return false;
                }
            }
        }
        true
    }

    /// The class whose instance encloses a class or trait nested in a class, as scalac's outer
    /// accessor returns it.
    pub(super) fn enclosing_instance_class(&self, c: ClassId) -> Option<ClassId> {
        let info = self.syms.class(c);
        let Owner::Class(o) = info.owner else { return None };
        let nested = matches!(info.kind, ClassKind::Class | ClassKind::Trait | ClassKind::GivenImpl) && info.mods & mods::JAVA_STATIC == 0 && self.syms.class(o).kind != ClassKind::Object;
        nested.then_some(o)
    }

    /// The member of `c` returning its enclosing instance: a class defines it from the outer
    /// instance it captured, the classes mixing in a trait define the trait's.
    #[cold]
    #[inline(never)]
    pub(super) fn outer_accessor(&mut self, c: ClassId) -> SymId {
        if self.shared_class(c) {
            self.with_loader(|w| w.outer_accessor_unlocked(c))
        } else {
            self.outer_accessor_unlocked(c)
        }
    }

    pub(super) fn outer_accessor_unlocked(&mut self, c: ClassId) -> SymId {
        if let Some(&s) = self.outer_accessors.get(&c) {
            return s;
        }
        let o = self.enclosing_instance_class(c).expect("an inner class");
        // An object nested in a class goes by the object's name, its class's in the program
        // (`E`) and read from another module's products (`E$` beside a companion class) alike.
        let (file, owner_name, name) = {
            let info = self.syms.class(c);
            let name = info.inner_object.map_or(info.name, |v| self.syms.sym(v).name);
            (info.file, self.syms.class(o).name, name)
        };
        // A given's class has scalac's, as its class file is scalac's layout (`jvm::static_given_objects`),
        // and so has every class on the JVM, whose class files a scalac downstream calls the
        // accessor of by `ExplicitOuter.outerAccName` (`p$O$I$$$outer`); JavaScript and the
        // interpreter keep the shorter name.
        let name = if self.jvm || self.is_library_class(c) && !self.is_product_class(c) || self.syms.class(c).kind == ClassKind::GivenImpl {
            self.scalac_outer_accessor_name(c)
        } else {
            format!("$outer${}${}", self.name_str(owner_name), self.name_str(name))
        };
        let name = self.interner.intern(&name);
        let ret = self.syms.this_type(o);
        let s = self.syms.new_sym(name, SymKind::Def, mods::ABSTRACT, Owner::Class(c), file, None, Span::default());
        let mut info = self.syms.sym_mut(s);
        info.sig = Some(Arc::new(MethodSig::value(ret)));
        info.state().set(Completion::Done);
        self.syms.add_member(c, s);
        self.outer_accessors.insert(c, s);
        s
    }

    /// Whether `s` is an outer accessor the typer made (`outer_accessor`, or its definition in a
    /// class mixing in a trait), under teq's name or scalac's.
    pub fn is_outer_accessor(&self, s: SymId) -> bool {
        let info = self.syms.sym(s);
        let name = self.interner.get(info.name);
        info.def.is_none() && (name.starts_with("$outer$") || name.ends_with("$$$outer"))
    }

    /// scalac's name for the outer accessor of a jar's class, which its class file declares and
    /// its methods call: `p$Outer$Inner$$$outer`, the qualified name with `$` between the parts
    /// and an object's own `$` left out.
    fn scalac_outer_accessor_name(&self, c: ClassId) -> String {
        let name = crate::tasty::write::scala_name(self, c).replace("$.", ".").replace('.', "$");
        // A given object's class is a module class, `T$given_G$`, as an inner object's.
        let info = self.syms.class(c);
        let module = info.kind == ClassKind::GivenImpl
            && info.def.map_or(false, |d| matches!(&self.ast(info.file).def(d).kind, DefKind::Given(g) if g.tparams.is_empty() && g.clauses.is_empty()));
        format!("{}{}$$$outer", name, if module { "$" } else { "" })
    }

    /// The outer accessors that the class `c` defines: its own, and those of the traits nested
    /// in a class that it mixes in, each returning the enclosing instance of `c` that derives
    /// from the trait's outer class.
    pub(super) fn define_outer_accessors(&mut self, c: ClassId) -> Vec<FunId> {
        if self.shared_class(c) {
            // Whether there is one to define is read from the records of `c`'s bases, which its
            // completion fixed: the lock is taken only for one.
            if !self.has_outer_accessor_bases(c) {
                return Vec::new();
            }
            self.with_loader(|w| w.define_outer_accessors_unlocked(c))
        } else {
            self.define_outer_accessors_unlocked(c)
        }
    }

    /// Whether `c` or a trait it mixes in is nested in a class: the bases an outer accessor is
    /// defined for (`define_outer_accessors_unlocked`).
    fn has_outer_accessor_bases(&self, c: ClassId) -> bool {
        // The traits `Desugar.classDef` gives (`rule_prefix`) are top-level.
        let info = self.syms.class(c);
        let own = std::iter::once(&info.base_types[0]).chain(&info.base_types[1 + info.rule_prefix as usize..]);
        own.into_iter().any(|&(b, _)| (b == c || self.syms.class(b).kind == ClassKind::Trait) && self.enclosing_instance_class(b).is_some())
    }

    pub(super) fn define_outer_accessors_unlocked(&mut self, c: ClassId) -> Vec<FunId> {
        let mut funs = Vec::new();
        // The traits `Desugar.classDef` gives (`rule_prefix`) are top-level.
        let bases: Vec<ClassId> = {
            let info = self.syms.class(c);
            std::iter::once(&info.base_types[0]).chain(&info.base_types[1 + info.rule_prefix as usize..]).map(|&(b, _)| b).collect()
        };
        for b in bases {
            if b != c && self.syms.class(b).kind != ClassKind::Trait {
                continue;
            }
            let Some(o) = self.enclosing_instance_class(b) else { continue };
            if b != c && self.superclass_mixes_in(c, b) {
                continue;
            }
            // A pure interface takes no outer (`ExplicitOuter.needsOuterIfReferenced`): no
            // body of it reads one, and no outer test asks for one (`outer_tested`).
            if b != c && self.pure_interface(b) {
                continue;
            }
            let path = if b == c { None } else { self.parent_path_outer(c, b) };
            let Some(body) = path.or_else(|| self.outer_instance_for(c, o)) else { continue };
            let declared = self.outer_accessor(b);
            let s = if b == c {
                self.syms.sym_mut(declared).mods = mods::FINAL;
                declared
            } else {
                let (name, file, sig) = {
                    let info = self.syms.sym(declared);
                    (info.name, self.syms.class(c).file, info.sig.clone())
                };
                let s = self.syms.new_sym(name, SymKind::Def, mods::FINAL, Owner::Class(c), file, None, Span::default());
                let mut info = self.syms.sym_mut(s);
                info.sig = sig;
                info.state().set(Completion::Done);
                self.syms.add_member(c, s);
                s
            };
            let f = self.prog.add_fun(TFun { sym: s, params: Vec::new(), defaults: Vec::new(), body: Some(body), body_unconsuming: false, captures: 0, lifted: false });
            self.fun_of_sym.insert(s, f);
            funs.push(f);
        }
        funs
    }

    /// The instance of `o` that encloses the class `c` being defined: the nearest enclosing
    /// instance deriving from it, or, for an object nested in a class (`Existential.Bounded`
    /// mixed into `Existentials.Impl`), that object read from the enclosing instance holding it.
    fn outer_instance_for(&mut self, c: ClassId, o: ClassId) -> Option<TExprId> {
        let in_frames = |t: &Self, k: ClassId| k != c && t.env.frames.iter().any(|f| matches!(f, Frame::Class(x) if *x == k));
        let holder = self.holder_of(o);
        if in_frames(self, holder) {
            return Some(self.this_ref(holder));
        }
        if holder == c {
            return None;
        }
        let val = self.syms.class(o).inner_object?;
        let Owner::Class(k) = self.syms.class(o).owner else { return None };
        let object_holder = self.holder_of(k);
        if !in_frames(self, object_holder) {
            return None;
        }
        let recv = self.this_ref(object_holder);
        Some(self.prog.add(TExpr::Field(recv, val)))
    }

    /// The enclosing instance the parents of `c` give the trait `b` nested in a class: the
    /// prefix of `c`'s base type of `b` (`object Z extends C.D`, `class I extends Test.a.Inner`,
    /// `new b.Inner {}`, an alias of one), its value read from inside the class, as dotty's
    /// `ExplicitOuter.outerPrefix` reads the parent type's prefix. None where the base type is
    /// the bare trait or the trait through an enclosing class's `this`, whose enclosing instance
    /// is the one in scope (`outer_instance_for`).
    fn parent_path_outer(&mut self, c: ClassId, b: ClassId) -> Option<TExprId> {
        let base = self.syms.class(c).base_types.iter().find(|&&(k, _)| k == b).map(|&(_, t)| t)?;
        let Type::Nested(p, _) = self.types.get(base) else { return None };
        if matches!(self.types.get(p), Type::This(_)) {
            return None;
        }
        self.prefix_value(p)
    }

    /// Whether the superclass of `c`, a class teq checks, mixes in the trait `b`, whose outer
    /// accessor it then defines for `c` as well.
    fn superclass_mixes_in(&self, c: ClassId, b: ClassId) -> bool {
        self.syms.class(c).superclass.is_some_and(|s| !self.is_library_class(s) && self.syms.class(s).base_types.iter().any(|&(x, _)| x == b))
    }

    /// The parameter that stands for the enclosing instance `o` in the secondary constructor
    /// `ctor` of a class nested in a class, and in its default getters (dotty's `ExplicitOuter`
    /// outer parameter, the companion's outer where the getters are): one per constructor, a cell
    /// when the constructor is every worker's, since its typing and a getter's completion may run
    /// on different workers, and the emitters bind the getter's parameter to this one symbol.
    pub(super) fn ctor_outer_param(&mut self, ctor: SymId, o: ClassId) -> SymId {
        if let Some(&p) = self.ctor_outer_params.get(&ctor) {
            return p;
        }
        if self.shared_sym(ctor) {
            return self.with_loader(|w| w.ctor_outer_param_unlocked(ctor, o));
        }
        self.ctor_outer_param_unlocked(ctor, o)
    }

    fn ctor_outer_param_unlocked(&mut self, ctor: SymId, o: ClassId) -> SymId {
        if let Some(&p) = self.ctor_outer_params.get(&ctor) {
            return p;
        }
        let name = self.interner.intern("$outer");
        let span = self.syms.sym(ctor).span;
        let p = self.new_local(name, SymKind::Param, self.syms.this_type(o), span);
        self.ctor_outer_params.insert(ctor, p);
        p
    }

    /// The local that stands for `C.this` in the classes nested in `c`: one per class, a cell
    /// when the class is every worker's, since the class's check and
    /// the bodies that name the enclosing instance may run on different workers.
    pub(super) fn outer_this_sym(&mut self, c: ClassId) -> SymId {
        if let Some((o, p)) = self.ctor_outer.filter(|&(o, _)| o == c) {
            debug_assert_eq!(o, c);
            return p;
        }
        if let Some(&s) = self.outer_this.get(&c) {
            return s;
        }
        if self.shared_class(c) {
            return self.with_loader(|w| w.outer_this_sym_unlocked(c));
        }
        self.outer_this_sym_unlocked(c)
    }

    fn outer_this_sym_unlocked(&mut self, c: ClassId) -> SymId {
        if let Some(&s) = self.outer_this.get(&c) {
            return s;
        }
        // A local enum's companion made without a definition by its enum's position.
        let (span, file, def) = {
            let info = self.syms.class(self.syms.placed_class(c));
            (info.span, info.file, info.def)
        };
        // The local stands for `C.this`, so its type is that singleton: a member type reached
        // through it (`$this.Self`) is the one reached through `C.this`.
        let ty = self.types.mk(Type::This(c));
        // By the class's position, since its id depends on what was typed before it: on the
        // std files entered, and between a fresh build and a rebuild in watch mode; a product's
        // class by its place in its source.
        // A product's class not converted yet (a downstream's `new o.Inner` names it first) by
        // its definition's place in the product, where its conversion puts it.
        let place = self.product_position(file, def).or_else(|| self.unconverted_product_place(c));
        let position = match place {
            Some((token, offset)) => format!("{}_{}", crate::source::tag_text(token), offset),
            None => self.prog.position(file, span.start),
        };
        let name = format!("$this{}", position);
        let name = self.interner.intern(&name);
        let s = self.new_local(name, SymKind::Val, ty, span);
        self.outer_this.insert(c, s);
        s
    }
}

/// How a class takes part in `capture_through_nested`.
#[derive(Clone, Copy, PartialEq, Eq)]
enum Part {
    /// The lifted class whose captures the others take.
    Root,
    /// A class nested in it: they follow its outer instance.
    Nested,
    /// An anonymous or local class inside it: they follow what it captures.
    Lifted { anon: bool },
}

/// The declarations `TypeOps.classBound` leaves out of an anonymous class's refinements
/// (`missingDecls`), which their information avoids: its classes and objects' classes, its private
/// aliases and its private values.
#[derive(Default)]
struct Missing {
    classes: Vec<ClassId>,
    aliases: Vec<AliasId>,
    terms: Vec<SymId>,
}

impl Missing {
    fn is_empty(&self) -> bool {
        self.classes.is_empty() && self.aliases.is_empty() && self.terms.is_empty()
    }
}

/// Whether a member named `name` is an outer accessor the typer made (`Worker::outer_accessor`), by
/// teq's name (`$outer$O$I`) or by scalac's, which the JVM's carry (`p$O$I$$$outer`, a member of
/// no definition).
pub fn is_outer_accessor_name(name: &str, defined: bool) -> bool {
    name.starts_with("$outer") || !defined && name.ends_with("$$$outer")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn anonymous_parents_keep_the_java_constructor_through_an_alias() {
        let source = include_str!("../../tests/cases/anonymous_subclass_jdk_generic.scala");
        crate::with_typed_program("visitor", source, &["--target", "jvm"], |w| {
            assert!(!w.diags.has_errors());
            let java = &w.loaded.as_ref().unwrap().java;
            let mut count = 0;
            for tc in w.prog.classes.iter() {
                let info = w.syms.class(tc.id);
                if info.kind == ClassKind::Anon && !w.source(info.file).is_std {
                    let via = tc.parent_via.expect("the typed parent call retained its constructor");
                    let selected = java.syms.get(&via).expect("the selected Java declaration");
                    assert_eq!(Some(selected.class), info.superclass);
                    assert_eq!(java.classes.get(&selected.class).unwrap().cf.name, "java/nio/file/SimpleFileVisitor");
                    assert_eq!(w.java_ctor_descriptor(via).as_deref(), Some("()V"));
                    count += 1;
                }
            }
            assert_eq!(count, 3);
        });
    }

    #[test]
    fn anonymous_constructor_belongs_to_the_written_parent_clause() {
        let source = "class C(val n: Int = 3)
@main def capacity(): Unit =
  val q = new AnyRef with C(7) { def marker: Int = 1 }
  assert(q.n == 7)
  println(q.n)";
        crate::with_typed_program("capacity", source, &["--target", "jvm"], |w| {
            let mut anon = w.prog.classes.iter().filter(|tc| {
                let info = w.syms.class(tc.id);
                info.kind == ClassKind::Anon && !w.source(info.file).is_std
            });
            let tc = anon.next().expect("the anonymous subclass");
            assert!(tc.parent_via.is_none());
            assert!(tc.parent_args.is_none());
            assert!(anon.next().is_none());
        });
    }
}

#[cfg(test)]
mod depth_exit_pins {
    use super::*;

    /// `TypeOps.avoid`'s `AvoidMap` traverses a finite type whole, guarding only actual recursion:
    /// a missing class under 26 retained alias applications, each canonically `Int`, is seen. teq's
    /// `mentions_missing` stops at its `depth > 24` exit, a bound master's walks carry and a part of its own lifts
    /// (TABLE.md section 6).
    #[test]
    #[ignore = "waits for the part lifting the walks' depth exits"]
    fn depth_exits_lifted_a_missing_class_under_twenty_six_retained_records_is_seen() {
        const PROGRAM: &str = "class Local\nobject O:\n  type K[A] = Int\n@main def run(): Unit = println(1)\n";
        crate::with_typed_program("pin-depth-exits", PROGRAM, &["--semantic-types"], |w| {
            let local = (0..w.syms.classes.len()).map(|i| ClassId(i as u32)).find(|&c| w.name_ref(w.syms.class(c).name) == "Local").expect("Local");
            let k = (0..w.syms.aliases.len()).map(|i| AliasId(i as u32)).find(|&a| w.name_ref(w.syms.aliases[a.idx()].name) == "K").expect("K");
            w.complete_alias(k);
            let int = w.b.t_int;
            let mut t = w.types.class(local, &[]);
            for _ in 0..26 { // past teq's depth > 24 exit, which dotty's AvoidMap does not have
                let args = w.types.list(&[t]);
                t = w.types.retained(int, crate::types::Retention::Alias(k, args));
            }
            let missing = Missing { classes: vec![local], aliases: Vec::new(), terms: Vec::new() };
            assert!(w.mentions_missing(t, &missing, 0), "the missing class under 26 records");
        });
    }
}

/// Whether `env` names a record of a worker's own chunk (`arena::LOCAL_BASE`): a local, a type
/// parameter, a class or an alias of its scopes, or an import's package or class.
fn names_own_records(env: &Env) -> bool {
    let own = |id: u32| id >= crate::arena::LOCAL_BASE;
    env.frames.iter().any(|f| match f {
        Frame::Locals { names, tparams, givens, classes, aliases, .. } => {
            names.iter().any(|&(_, s)| own(s.0))
                || tparams.iter().any(|&(_, p)| own(p.0))
                || givens.iter().any(|&s| own(s.0))
                || classes.iter().any(|&(_, c)| own(c.0))
                || aliases.iter().any(|&(_, a)| own(a.0))
        }
        Frame::Class(c) | Frame::Ctor(c) => own(c.0),
    }) || env.imports.iter().any(|i| match i.target {
        super::ImportTarget::PkgMember(p, _) | super::ImportTarget::PkgAll(p) | super::ImportTarget::PkgGivens(p) => own(p.0),
        super::ImportTarget::ClassMember(c, _) | super::ImportTarget::ClassAll(c) | super::ImportTarget::ClassGivens(c) => own(c.0),
        _ => false,
    })
}
