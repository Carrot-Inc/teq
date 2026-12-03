use super::resolve::{TermRef, TypeRef};
use super::Worker;
use crate::ast::{mods, DefKind, Expr, ExprId, ListRef, Pat, PatId};
use crate::names;
use crate::source::Span;
use crate::symbols::*;
use crate::tir::*;
use crate::tir::capture::PatForm;
use crate::types::*;

impl<'a> Worker<'a> {
    pub fn type_match(
        &mut self,
        scrut: ExprId,
        cases: ListRef,
        span: Span,
        expected: Option<TypeId>,
    ) -> (TExprId, TypeId) {
        let ast = self.cur_ast();
        let partial = std::mem::take(&mut self.partial_match);
        // The tuple of a case lambda's parameters, which its match is on (`type_lambda`).
        let (ts, sty) = match self.case_scrutinee.take() {
            Some((e, te, ty)) if e == scrut => (te, ty),
            other => {
                self.case_scrutinee = other;
                self.type_expr(scrut, None)
            }
        };
        // Over a parameter of the body under expansion the patterns are typed against the
        // parameter's declared type, as scalac typed them at the definition.
        let sty = match self.proxy_declared(ts) {
            Some(t) => t,
            None => self.solve_in(sty),
        };
        // A selector of a primitive type an erased call gave is the primitive, as dotty's
        // selector val of that type holds it.
        let ts = self.unbox_erased(ts, sty);
        // The patterns read the selector's type through its annotation, which the checks read.
        let checked = self.has_runtime_checked(sty);
        let shape = if checked {
            let z = self.zonk(sty);
            self.types.unannotated(z)
        } else {
            sty
        };
        let pty = self.selector_type(scrut, ts, shape);
        let clauses = ast.case_list(cases).to_vec();
        // A match whose cases are the expected match type's (dotty's `isMatchTypeShaped`): each
        // body is typed against its case's body, the match is the match type
        // (`typedDependentMatchFinish`).
        let dependent = self.match_type_shaped(expected, pty, &clauses);
        let exp = self.branch_expected(expected);
        let mut out: Vec<TCase> = Vec::with_capacity(clauses.len());
        let mut body_types: Vec<TypeId> = Vec::with_capacity(clauses.len());
        let guide = if exp.is_none() { Some(self.branch_guide(expected)) } else { None };
        let mut caught_all = false;
        // A member's pattern definition: its case irrefutable (`MatchCheck.IrrefutablePatDef`).
        let patdef = ast.patdef_scrutinees.contains(&scrut).then(|| match ast.expr(scrut) {
            Expr::Unchecked(e) => ast.expr_span(e),
            _ => ast.expr_span(scrut),
        });
        for c in &clauses {
            self.push_scope();
            let gadt_mark = self.gadt.len();
            let binders_mark = self.cmp.case_binders.len();
            let was_open = std::mem::replace(&mut self.gadt_open, true);
            let was_dead = std::mem::replace(&mut self.dead_case, caught_all);
            let pat = self.type_pattern(c.pat, pty);
            if let Some(rhs) = patdef.filter(|_| !checked) {
                self.check_irrefutable(pat, c.pat, sty, Some(rhs));
            }
            self.dead_case = was_dead;
            caught_all |= c.guard.is_none() && self.catches_all(c.pat);
            self.gadt_open = was_open;
            let guard = c.guard.map(|g| self.check_expr(g, self.b.t_boolean));
            let case_body = match &dependent {
                Some((_, mcases)) => self.dependent_case_body(mcases[out.len()], binders_mark),
                None => None,
            };
            let (body, bty) = match case_body.or(exp) {
                Some(t) => self.type_expr_adapted(c.body, Some(t)),
                None => {
                    let (te, ty) = self.type_expr(c.body, guide);
                    let r = self.branch_to_var_bound(te, ty, expected, c.body, guide);
                    self.guide_with(guide.unwrap(), r.1);
                    r
                }
            };
            self.gadt.truncate(gadt_mark);
            self.cmp.case_binders.truncate(binders_mark);
            self.pop_scope();
            out.push(TCase { pat, guard, body });
            body_types.push(bty);
        }
        let result_ty = match (&dependent, exp) {
            (Some((mt, _)), _) => *mt,
            (None, Some(t)) => self.joined_branches(t, &body_types),
            (None, None) => {
                let mut branches: Vec<(TExprId, TypeId)> =
                    out.iter().map(|c| c.body).zip(body_types.iter().copied()).collect();
                self.harmonize_literals(&mut branches);
                let mut acc = NOTHING;
                for &(_, t) in &branches {
                    let t = self.solve_bounded_in(t);
                    acc = if self.canon(acc) == NOTHING { t } else { self.lub(acc, t) };
                }
                self.solve_in(acc)
            }
        };
        let l = self.prog.cases.push_slice(&out);
        // `: @unchecked` turns both checks off (`exhaustivityCheckable`, `reachabilityCheckable`),
        // `.runtimeChecked` exhaustivity alone: its cases' reachability is still checked.
        if !ast.is_unchecked(scrut) {
            let partial = partial || checked;
            // A named tuple is erased by the check, which notes it.
            let broken = ast.broken_cases_in(cases);
            // E029 stands at the scrutinee, where `checkExhaustivity` reports it (`m.selector`,
            // Space.scala 951), clear of the cases' own warnings, which would hide one standing
            // over them (`UniqueMessagePositions`); a scrutinee without a place of its own (a
            // pattern-matching function's) leaves it at the match.
            let selector = ast.expr_span(scrut);
            let at = if selector.start >= span.start && selector.end <= span.end && selector.end > selector.start { selector } else { span };
            self.defer_match_check(sty, out, clauses, partial, at, broken);
        }
        let e = self.prog.add(TExpr::Match(ts, l));
        // TypeAssigner's `Match`: the cases' types joined (`annotated_join_type`) where one is annotated.
        let annotated = dependent.is_none() && body_types.iter().any(|&t| self.has_runtime_checked(t));
        let result_ty = if annotated {
            let ast = self.cur_ast();
            let bodies: Vec<(TExprId, TypeId, Option<ExprId>)> = self.prog.cases[l.range()].iter().zip(&body_types).zip(ast.case_list(cases)).map(|((c, &t), w)| (c.body, t, Some(w.body))).collect();
            self.annotated_join_type(&bodies).unwrap_or(result_ty)
        } else {
            result_ty
        };
        if let Some(record) = self.branch_types.as_mut() {
            record.insert(e, body_types);
        }
        (e, result_ty)
    }

    /// The expected match type and its cases where the match has their shape, dotty's
    /// `isMatchTypeShaped`: as many cases, no guard, a scrutinee that conforms to the match
    /// type's, and every pattern a typed pattern whose type is its case's pattern with the
    /// case's binders taken by the pattern's own type variables (`instantiateMatchTypeProto`),
    /// or a wildcard where the case's pattern is `Any`. The patterns are typed to tell, in an
    /// attempt undone after.
    fn match_type_shaped(&mut self, expected: Option<TypeId>, sty: TypeId, clauses: &[crate::ast::CaseClause]) -> Option<(TypeId, Vec<MatchCase>)> {
        let exp = self.deref(expected?);
        let mt = match self.types.get(exp) {
            Type::Match(..) => exp,
            Type::Alias(a, args) if self.is_match_alias(a) => self.alias_expansion(a, args)?,
            _ => return None,
        };
        let Type::Match(scrut, m) = self.types.get(mt) else { return None };
        let mcases: Vec<MatchCase> = self.types.match_info(m).cases.to_vec();
        if mcases.len() != clauses.len() || clauses.iter().any(|c| c.guard.is_some()) {
            return None;
        }
        let ast = self.cur_ast();
        let unbound = |p: PatId| match ast.pat(p) {
            Pat::Bind(_, Some(inner)) => inner,
            _ => p,
        };
        if !clauses.iter().all(|c| matches!(ast.pat(unbound(c.pat)), Pat::Typed(..) | Pat::Wildcard)) {
            return None;
        }
        let mark = self.snapshot();
        let conforms = self.is_sub(sty, scrut);
        self.rollback(&mark);
        if !conforms {
            return None;
        }
        let attempt = self.attempt();
        let mut shaped = true;
        for (c, &mc) in clauses.iter().zip(&mcases) {
            self.push_scope();
            let binders_mark = self.cmp.case_binders.len();
            let was_open = std::mem::replace(&mut self.gadt_open, true);
            self.type_pattern(c.pat, sty);
            self.gadt_open = was_open;
            let fits = match ast.pat(unbound(c.pat)) {
                Pat::Typed(_, ty) => match (self.resolve_type_quiet(ty), self.instantiated_case(mc, binders_mark)) {
                    (Some(t), Some((pattern, _))) => self.is_same(t, pattern),
                    _ => false,
                },
                _ => self.types.items(mc.binders).is_empty() && self.is_same(mc.pattern, ANY),
            };
            self.cmp.case_binders.truncate(binders_mark);
            self.pop_scope();
            if !fits {
                shaped = false;
                break;
            }
        }
        self.retract(attempt);
        shaped.then_some((mt, mcases))
    }

    /// The match type case `mc` with its binders taken by the type variables the case's pattern
    /// bound since `binders_mark`, in order: its pattern and its body.
    fn instantiated_case(&mut self, mc: MatchCase, binders_mark: usize) -> Option<(TypeId, TypeId)> {
        let binders: Vec<TypeId> = self.types.items(mc.binders).to_vec();
        let bound: Vec<TypeId> = self.cmp.case_binders[binders_mark..].iter().map(|&(_, t)| t).collect();
        if binders.len() != bound.len() {
            return None;
        }
        let subst: Subst = binders.iter().zip(&bound).filter_map(|(&b, &t)| match self.types.get(b) {
            Type::Param(p) => Some((p, t)),
            _ => None,
        }).collect();
        Some((self.types.subst(mc.pattern, &subst), self.types.subst(mc.body, &subst)))
    }

    /// The expected type of a dependent match's case body (`match_type_shaped`).
    fn dependent_case_body(&mut self, mc: MatchCase, binders_mark: usize) -> Option<TypeId> {
        self.instantiated_case(mc, binders_mark).map(|(_, body)| body)
    }

    /// The type a match's patterns are typed against, dotty's `selType` (`typedMatch`): the
    /// selector's type widened, a reference (a value, a parameter, a parameterless member) to
    /// its underlying type and a constant type to its class, unless the selector's own type is
    /// a constant one (a literal, an operation dotty's `ConstFold` folds, a call answering a
    /// literal type), which stays. So `case _: T` over a parameter `x: 1` searches a
    /// `TypeTest[Int, T]`, over the literal `1` a `TypeTest[1, T]`.
    fn selector_type(&mut self, scrut: ExprId, ts: TExprId, sty: TypeId) -> TypeId {
        if self.selector_is_reference(scrut, ts) {
            let t = self.widen_path(sty);
            return self.widen_lit(t);
        }
        if matches!(self.types.get(sty), Type::Lit(_)) || self.widened_constant(ts) {
            return sty;
        }
        match self.fold_constant_as_typed(ts) {
            Some(v) => self.types.lit(v),
            None => sty,
        }
    }

    /// Whether the selector `e`, typed to `te`, is a reference as dotty types one (a `TermRef`,
    /// or `this`): a name or a selection that is no application, where `one` of a `def one():
    /// 1` is one, adapted to `one()`.
    pub(super) fn selector_is_reference(&mut self, e: ExprId, te: TExprId) -> bool {
        let ast = self.cur_ast();
        let mut e = e;
        while let Expr::Parens(inner) = ast.expr(e) {
            e = inner;
        }
        if !matches!(ast.expr(e), Expr::Ident(_) | Expr::SymRef(_) | Expr::Select(..) | Expr::This | Expr::QualThis(_) | Expr::ThisOf(_)) {
            return false;
        }
        match self.prog.expr(te) {
            TExpr::CallStatic(s, _) | TExpr::CallMethod(_, s, _) => self.sig_arc(s).clauses.is_empty(),
            _ => true,
        }
    }

    fn resolve_type_quiet(&mut self, ty: crate::ast::TyExprId) -> Option<TypeId> {
        let n = self.diags.items.len();
        self.pattern_type_depth += 1;
        let t = self.resolve_type(ty);
        self.pattern_type_depth -= 1;
        self.drop_reported_since(n);
        (t != ERROR).then_some(t)
    }

    /// The class an export's type forwarder named `n` of class `c` (or of its bases) stands for:
    /// a `FINAL EXPORTED` alias of a class is that class, as its companion is the class's
    /// (`NamerOps.typeConstructorCompanion`).
    fn exported_member_class(&mut self, c: ClassId, n: crate::intern::Name) -> Option<ClassId> {
        let mut seen = Vec::new();
        let mut stack = vec![c];
        while let Some(k) = stack.pop() {
            if seen.contains(&k) || seen.len() > 64 {
                continue;
            }
            seen.push(k);
            if let Some(&a) = self.syms.class(k).type_aliases.get(&n) {
                return if self.syms.aliases[a.idx()].exported { self.exported_alias_class(a).or_else(|| self.exported_case_class(a)) } else { None };
            }
            let parents = self.syms.class(k).parents.clone();
            stack.extend(parents.into_iter().rev().filter_map(|t| self.class_of(t)));
        }
        None
    }

    /// The case class an exported alias stands for in a constructor pattern where the class has its
    /// companion, the source's or `Desugar.classDef`'s: the export forwards that object too, a stable
    /// path whose extractor the pattern takes (`AppPrelude.Nel(h, _)`, `typedUnApply` of the forwarder).
    fn exported_case_class(&mut self, a: crate::types::AliasId) -> Option<ClassId> {
        let TypeRef::Class(k) = self.forwarded_type_target(TypeRef::Alias(a))? else { return None };
        let info = self.syms.class(k);
        (info.kind == ClassKind::Class && info.mods & crate::ast::mods::CASE != 0 && info.companion.is_some()).then_some(k)
    }

    /// The class whose companion a stable value `s` is: an object nested in a class or a block, or
    /// any value of an object's type (`val FooAlias: Foo.type = Foo`), whose `unapply` the pattern
    /// selects (`typedUnApply`), the companion's.
    fn module_val_companion(&mut self, s: SymId) -> Option<ClassId> {
        let ret = self.sig_of(s).ret;
        let ret = self.deref(ret);
        let ret = self.types.strip_nested(ret);
        let Type::Class(o, _) = self.types.get(ret) else { return None };
        if !self.mirror_module(o) {
            return None;
        }
        self.syms.class(o).companion
    }

    /// Resolves the class named by a constructor pattern.
    pub(super) fn pattern_class(&mut self, path: ExprId, report: bool) -> Option<ClassId> {
        let ast = self.cur_ast();
        let span = ast.expr_span(path);
        let found = match ast.expr(path) {
            Expr::SymRef(s) => match self.syms.sym(s).kind {
                SymKind::Object(o) => self.syms.class(o).companion,
                // An object nested in a class or a block: its val.
                SymKind::Val => self.module_val_companion(s),
                _ => None,
            },
            Expr::Ident(name) => match self.lookup_type(name) {
                Some(TypeRef::Class(c)) => Some(c),
                Some(TypeRef::Alias(a)) if self.loaded.is_some() && self.aliased_class(a).is_some() => self.aliased_class(a),
                // A class nested in a class that `c` inherits (`inherited_type_member`).
                Some(TypeRef::Member(c, n)) if self.inherited_inner_class(c, n).is_some() => self.inherited_inner_class(c, n),
                // An export's type forwarder a base trait holds: the class it forwards.
                Some(TypeRef::Member(c, n)) if self.exported_member_class(c, n).is_some() => self.exported_member_class(c, n),
                // A class nested in the class of a value an import opens (`case Match(q)` after
                // `import fw.*`), the import's `fw.Match`.
                Some(TypeRef::ValueMember(v, n)) if self.value_nested_class(v, n).is_some() => self.value_nested_class(v, n),
                _ => match self.lookup_term(name) {
                    Some(TermRef::Class(c)) => Some(c),
                    // A case class's name imported from a value (`import b.I`): its companion,
                    // or the constructor proxy of a class with none.
                    Some(TermRef::ValueClass(_, c)) => Some(c),
                    Some(TermRef::Global(s) | TermRef::ModuleMember(_, s) | TermRef::This(_, s) | TermRef::ValueMember(_, s) | TermRef::Local(s)) => {
                        let ret = self.syms.sym(s).sig.as_ref().map(|sig| sig.ret);
                        let inner_object = ret.and_then(|t| match self.types.get(self.types.strip_nested(t)) {
                            Type::Class(o, _) if self.syms.class(o).inner_object.is_some() => Some(o),
                            _ => None,
                        });
                        match self.syms.sym(s).kind {
                            SymKind::Object(o) => self.syms.class(o).companion,
                            // An export's stable forwarder of an object is a path to the object
                            // (`StableRealizable`, `final def O: p.O.type`): its companion is the
                            // case class (`NonEmptyList` exported by a trait an object extends).
                            SymKind::Def if self.syms.sym(s).stable => self.forwarded_object(s).and_then(|o| self.syms.class(o).companion),
                            // A val of an object nested in a class, a companion: its own, or the
                            // alias an import from a local value makes (`import b.I`).
                            SymKind::Val if inner_object.is_some() => inner_object.and_then(|o| self.syms.class(o).companion),
                            // A val of an object's type stands for the object (`val :: : ::.type`
                            // of a package object, `val FooAlias: Foo.type = Foo`): the extractor
                            // is the object's (`FooAlias.unapply`).
                            SymKind::Val => {
                                let ty = self.sig_of(s).ret;
                                match self.types.get(ty) {
                                    Type::Class(o, _) if self.syms.class(o).kind == ClassKind::Object => self.syms.class(o).companion,
                                    _ => None,
                                }
                            }
                            _ => None,
                        }
                    }
                    _ => None,
                },
            },
            Expr::Select(q, name) => match self.static_ref(q) {
                Some(TermRef::Package(p)) => match self.pkg_type(p, name) {
                    Some(TypeRef::Class(c)) => Some(c),
                    Some(TypeRef::Alias(a)) if self.loaded.is_some() => self.aliased_class(a),
                    _ => None,
                },
                _ => {
                    // Typed for its type alone: what the typing wrote goes.
                    let mark = self.attempt();
                    let (_, qty) = self.type_expr(q, None);
                    self.retract(mark);
                    // `Outer.this.Inner`: the class nested in the enclosing class, or in a
                    // class of its self type, which its `this` type intersects.
                    let mut classes = Vec::new();
                    let mut stack = vec![self.deref(qty)];
                    while let Some(t) = stack.pop() {
                        match self.types.get(t) {
                            Type::Inter(a, b) => {
                                stack.push(b);
                                stack.push(a);
                            }
                            _ => classes.extend(self.class_of(t)),
                        }
                    }
                    classes.into_iter().find_map(|o| match self.module_type(o, name) {
                        Some(TypeRef::Class(c)) => Some(c),
                        Some(TypeRef::Alias(a)) if self.loaded.is_some() && self.aliased_class(a).is_some() => self.aliased_class(a),
                        Some(TypeRef::Member(c, n)) if self.exported_member_class(c, n).is_some() => self.exported_member_class(c, n),
                        // A case class a base trait nests (`Enum` of `SealedHierarchies` from a
                        // trait whose self type mixes it in).
                        _ => self.nested_in_bases(o, name),
                    })
                }
            },
            _ => None,
        };
        if found.is_none() && report {
            let mut head = path;
            while let Expr::Select(q, _) = self.cur_ast().expr(head) {
                head = q;
            }
            let unbound = match self.cur_ast().expr(head) {
                Expr::Ident(n) if self.lookup_term(n).is_none() && self.lookup_type(n).is_none() => Some(n),
                _ => None,
            };
            match unbound {
                Some(n) => {
                    // the reference's MissingIdent, its plain branch
                    let msg = format!("Not found: {}", self.name_str(n));
                    self.not_found_error(n, span, msg, Some(crate::source::MissingKind::Term));
                }
                None => self.error(span, "this is not a case class or enum case"),
            }
        }
        found
    }

    /// A variable bound inside a pattern alternative, at any depth, is refused as dotty's
    /// `typedBind` refuses it under `Mode.InPatternAlternative` (E024); the binder stays bound.
    #[cold]
    #[inline(never)]
    fn check_alternative_binder(&mut self, name: crate::intern::Name, span: Span) {
        let msg = format!("Illegal variable {} in pattern alternative", self.name_str(name));
        self.error(span, msg);
    }

    fn nested_in_bases(&mut self, c: ClassId, name: crate::intern::Name) -> Option<ClassId> {
        self.complete_class(c);
        let bases: Vec<ClassId> = self.syms.class(c).base_types.iter().map(|&(b, _)| b).collect();
        bases.into_iter().find_map(|b| {
            self.complete_class(b);
            self.syms.class(b).nested.get(&name).copied()
        })
    }

    pub fn type_pattern(&mut self, p: PatId, sty: TypeId) -> TPatId {
        let tp = self.type_pattern_now(p, sty);
        if self.loaded.as_ref().map_or(false, |l| !l.replay_files.is_empty() && l.replay_files.contains_key(&self.env.file)) {
            let test = self.cur_ast().reader.as_deref().map_or(false, |r| r.replay.test_pats.contains_key(&p));
            if let (true, TPat::Test(t, ..)) = (test, self.prog.pats[tp.idx()]) {
                self.prog.leaf_tests.insert(t, ());
            }
        }
        if self.index.is_some() {
            if let Pat::Ctor(path, _) = self.cur_ast().pat(p) {
                self.index_pattern(path, tp);
                // A generic case class's instance the pattern matches (`Pair[Int]`), whose
                // fields signature help shows at the scrutinee's types, as an extractor's result;
                // another's fields are at their types already.
                if let TPat::Class(c, class_ty, ..) = self.prog.pats[tp.idx()] {
                    if !self.syms.class(c).tparams.is_empty() {
                        let span = self.cur_ast().pat_spans[p.idx()];
                        let ty = self.zonk(class_ty);
                        let te = self.prog.add(crate::tir::TExpr::Unit);
                        self.index_value(span, te, ty);
                    }
                }
            }
        }
        tp
    }

    /// A binder's type, simplified only where the simplification is known to be scalac's: a union at the top of
    /// the type whose members other than `Null` are each a class type of a class that is no object's (module)
    /// class and no value class, none of them below another. There `TypeOps.simplify`'s `OrType` arm drops `Null`
    /// and nothing else (`Null` is below such a class, `SymDenotations.isNullableClassAfterErasure`), and the
    /// answer is the union without it, made here and not asked of master's `simplified`, whose subtyping takes
    /// `Null` to be below an object's type as well. Every other type (an object's type or a singleton in the
    /// union, an intersection, a type parameter, an alias, a union inside an argument) is returned as it is, so a
    /// binder outside the set has the type master gives it. The part null-below-module-class and a port of
    /// `Typer.simplify` widen the set.
    fn binder_type(&mut self, t: TypeId) -> TypeId {
        let top = self.deref(t);
        let Type::Union(_, _, kind) = self.types.get(top) else { return t };
        let mut todo = vec![t];
        let (mut null, mut rest) = (false, Vec::new());
        while let Some(m) = todo.pop() {
            let m = self.deref(m);
            match self.types.get(m) {
                Type::Union(a, b, _) => todo.extend([b, a]),
                Type::Class(c, _) if c == self.b.null => null = true,
                Type::Class(c, _) if self.is_reference_class(c) && self.syms.class(c).kind != ClassKind::Object => rest.push(m),
                _ => return t,
            }
        }
        if !null || rest.is_empty() {
            return t;
        }
        for (i, &a) in rest.iter().enumerate() {
            for &b in &rest[i + 1..] {
                let mark = self.snapshot();
                let related = self.is_sub(a, b) || self.is_sub(b, a);
                self.rollback(&mark);
                if related {
                    return t;
                }
            }
        }
        let mut members = rest.into_iter();
        let first = members.next().expect("a member besides Null");
        members.fold(first, |acc, m| self.types.union_as(kind, acc, m))
    }

    fn type_pattern_now(&mut self, p: PatId, sty: TypeId) -> TPatId {
        let ast = self.cur_ast();
        let span = ast.pat_spans[p.idx()];
        match ast.pat(p) {
            Pat::Wildcard => self.prog.add_pat(TPat::Wildcard),
            Pat::Error => {
                self.error_nodes += 1;
                self.prog.add_pat(TPat::Wildcard)
            }
            // dotty's `typedBind` (Typer.scala 2952–2975) gives the binder its body's type after the
            // body's own `typedUnadapted` simplified it (the wildcard `_` typed `pt` and simplified,
            // `typedIdent` 626–627; an extractor's or a typed pattern's type), and `pt` as it is to
            // the binder of a stable identifier or a literal, of a named tuple's pattern
            // (`isNamedTuplePattern`) and of a tuple pattern past `Tuple22` (the `TupleXXL` arm). teq
            // simplifies where `binder_type` knows the simplification to be scalac's, and nowhere else.
            Pat::Bind(name, inner) => {
                let (inner_pat, ty) = match inner {
                    Some(i) => {
                        let tp = self.type_pattern(i, sty);
                        let ty = match self.extractor_binding_type(tp, sty) {
                            Some(t) => t,
                            None => self.narrowed_type(i, sty),
                        };
                        // The pattern under the binders between: `x @ (y @ p)` takes `y`'s type, which `p` decides.
                        let (mut under, mut under_ast) = (tp, i);
                        while let TPat::Bind(_, Some(inner)) = self.prog.pats[under.idx()] {
                            under = inner;
                            if let Pat::Bind(_, Some(j)) = ast.pat(under_ast) {
                                under_ast = j;
                            }
                        }
                        let keeps_pt = matches!(self.prog.pats[under.idx()], TPat::Equals(..))
                            || match ast.pat(under_ast) {
                                Pat::Tuple(subs) => {
                                    let subs = ast.pat_list(subs);
                                    let xxl = subs.len() > 22; // dotty's `TupleXXL`: past `Definitions.MaxTupleArity`
                                    xxl || subs.first().is_some_and(|&s| matches!(ast.pat(s), Pat::NamedField(..)))
                                }
                                _ => false,
                            };
                        let ty = if keeps_pt { ty } else { self.binder_type(ty) };
                        (Some(tp), ty)
                    }
                    None => (None, self.binder_type(sty)),
                };
                let sym = self.new_local(name, SymKind::Val, ty, span);
                self.bind_local(name, sym);
                if self.pattern_alternatives.last() == Some(&self.body_depth) {
                    self.check_alternative_binder(name, span);
                }
                if ast.given_binds.contains(&p) {
                    self.syms.sym_mut(sym).mods |= mods::GIVEN;
                    self.bind_given(sym);
                }
                self.prog.add_pat(TPat::Bind(sym, inner_pat))
            }
            Pat::Typed(inner, ty) => {
                if let Some((te, t)) = self.singleton_pattern(ty) {
                    self.forward_note_singleton_pattern(te, ty, inner);
                    let eq = self.prog.add_pat(TPat::Equals(te, true));
                    return match ast.pat(inner) {
                        Pat::Bind(name, None) => {
                            let sym = self.new_local(name, SymKind::Val, t, span);
                            self.bind_local(name, sym);
                            if self.pattern_alternatives.last() == Some(&self.body_depth) {
                    self.check_alternative_binder(name, span);
                }
                            self.prog.add_pat(TPat::Bind(sym, Some(eq)))
                        }
                        _ => eq,
                    };
                }
                let unchecked = type_unchecked(ast, ty) || (!self.unchecked_typed_pats.is_empty() && self.unchecked_typed_pats.contains(&p));
                let binders = self.bind_pattern_type_vars(ty);
                let reads = self.inline.tparam_reads.get();
                self.pattern_type_depth += 1;
                let t = self.resolve_type(ty);
                self.pattern_type_depth -= 1;
                self.bound_type_vars_by_params(&binders, t);
                let explicit = ast.reader.as_deref().and_then(|r| r.binder_bounds.get(&p)).cloned();
                if let Some(bounds) = explicit {
                    self.install_binder_bounds(&binders, &bounds);
                }
                // The JVM's test of an array sees its component's class: the test is checkable
                // as the written element type says, before the scrutinee fills its wildcards.
                let unchecked = unchecked
                    || (self.jvm && (self.checkable_array_test(t, sty) || array_element_args_wild(ast, ty)));
                let t = self.infer_type_pattern_args(t, sty);
                self.bound_type_pattern_vars(&binders, t, sty);
                if ast.reader.is_some() && super::loader::declared::dump_path().is_some() {
                    self.dump_binder_bounds(&binders, span, p);
                }
                // Conforming only by constraining an open variable of the scrutinee does not
                // make the test certain, nor does the refinement the case brings (`refine_gadt`):
                // `TypeTestsCasts` sees the scrutinee's own type. A scrutinee that conforms is
                // tested as dotty's `transformIsInstanceOf` tests it in a match: `true` where its
                // type is not null (`isNotNull`), else a test that it is not `null`
                // (`testNotNull`), which no type pattern takes, whatever the type a stored body's
                // abstract pattern type comes to at an expansion.
                let mark = self.snapshot();
                let held_before = self.cmp.held_through_bound;
                let conforms = self.is_sub(sty, t) && self.trail.len() == mark.at();
                // The scrutinee conforms by a member that a refinement of a type parameter's
                // bound declares, and by nothing written on its own type.
                let conforms_through_bound = conforms && self.cmp.held_through_bound != held_before;
                self.rollback(&mark);
                self.refine_gadt(t, sty);
                let always = conforms && !self.scrutinee_may_be_null(sty);
                let not_null = conforms && !always;
                // A scrutinee that equals the pattern's type only by the refinement (a captured
                // wildcard fixed to `Int` by `case l: Leaf[Int]`) keeps its own type past the
                // case, so the binding takes the pattern's, as under scalac.
                let equal = conforms && {
                    let back = self.is_sub(t, sty) && self.trail.len() == mark.at();
                    self.rollback(&mark);
                    back
                };
                // A pattern over an abstract type goes through the `TypeTest` or the `ClassTag`
                // in scope, unless its type is the scrutinee's (`tryWithTypeTest`, Typer.scala
                // 1382 to 1404; the guards at 1403 to 1404).
                if !equal && self.quote.level == 0 && self.abstract_pattern_type(t) {
                    if let Some(tp) = self.tag_pattern(p, inner, t, sty, span) {
                        self.forward_note_typed_pattern(tp, ty, inner, t);
                        return tp;
                    }
                }
                // dotty decides on the erased type (`TypeTestsCasts.transformTypeTest`): a scrutinee
                // that conforms to the pattern's type is tested by each part of it as erased
                // (`conforming_test`), a generic class's raw class being one its applications do not
                // conform to.
                let test = if conforms {
                    self.conforming_test(t, sty, not_null, span, 0)
                } else {
                    self.check_sensical_test(t, sty, span);
                    // A typed pattern's test: its wildcards ask nothing of the JVM's array test, whatever their
                    // bounds (`test_for_of`).
                    let test = self.test_for_of(t, sty, span, unchecked, true);
                    self.outer_tested(test, t, span)
                };
                self.mark_leaf_test(test, reads);
                if self.inline.checking > 0 {
                    self.note_leaf_test(test, t);
                }
                // Temporary: a member is not yet selected through a type parameter's bound, so a
                // scrutinee that conforms through its bound alone binds the pattern's type with
                // its own (`T & R` for a `T <: R` met by `case r: R`), on which the member is
                // selected; once selection reads a parameter's bound this condition goes.
                let narrowed = if conforms && !equal && !conforms_through_bound { sty } else { self.pattern_binding_type(sty, t) };
                let tp = self.type_pattern(inner, narrowed);
                self.last_typed_pattern = Some((p, narrowed));
                let typed = self.prog.add_pat(TPat::Test(test, t, tp));
                self.forward_note_typed_pattern(typed, ty, inner, t);
                typed
            }
            Pat::Lit(e) => {
                let (te, lit) = self.type_expr(e, Some(sty));
                let scrut = self.deref_canonical(sty);
                let te = self.literal_as(te, scrut);
                // `1 == x` on an `Any` is cooperative equality; only a primitive scrutinee
                // settles the literal's representation.
                let strict = self.is_numeric(scrut).is_some()
                    || scrut == self.b.t_string
                    || scrut == self.b.t_boolean
                    || scrut == self.b.t_unit
                    || matches!(self.prog.expr(te), TExpr::Null);
                if self.unused.on() {
                    self.mark_can_equal(lit, sty);
                }
                if self.pattern_asks_equality(lit, sty) {
                    self.check_pattern_equality(te, lit, sty, span);
                }
                self.prog.add_pat(TPat::Equals(te, strict))
            }
            Pat::StableId(path) => {
                let (te, pty) = self.type_expr(path, None);
                let unstable = match self.prog.expr(te) {
                    TExpr::Local(s) | TExpr::Static(s) | TExpr::Field(_, s) => {
                        matches!(self.syms.sym(s).kind, SymKind::Var | SymKind::Def)
                    }
                    _ => false,
                };
                if unstable {
                    let ast = self.cur_ast();
                    let name = match ast.expr(path) {
                        Expr::Ident(n) | Expr::Select(_, n) => self.name_str(n),
                        _ => String::new(),
                    };
                    self.error(span, format!("Stable identifier required, but `{}` found", name));
                }
                // A value's pattern has the value's singleton type in the reference, which no other
                // scrutinee type conforms to; an object's is its module's type.
                let module = matches!(self.prog.expr(te), TExpr::Module(_));
                let asks = !unstable && (!module || self.pattern_asks_equality(pty, sty));
                self.refine_gadt(pty, sty);
                if self.unused.on() {
                    self.mark_can_equal(pty, sty);
                }
                if asks {
                    self.check_pattern_equality(te, pty, sty, span);
                }
                let strict = match self.prog.expr(te) {
                    TExpr::Module(c) => !self.overrides_equals(c),
                    TExpr::Static(s) | TExpr::Field(_, s) => matches!(self.syms.sym(s).kind, SymKind::EnumValue(_)),
                    _ => false,
                };
                self.prog.add_pat(TPat::Equals(te, strict))
            }
            Pat::Ctor(path, subs) if !ast.notes.infix_pattern_ops.is_empty() && ast.notes.infix_pattern_ops.binary_search(&path).is_ok() => {
                // An infix extractor (`a Cons b`), checked as `Typer.typedInfixOp` does what it matches.
                self.last_unapply = None;
                let class = self.pattern_class(path, false);
                let is_case = class.is_some_and(|c| self.syms.class(c).mods & crate::ast::mods::CASE != 0 || self.syms.class(c).kind == ClassKind::EnumCase);
                let tp = self.type_ctor_pattern(path, subs, sty, span);
                // The `unapply` this pattern applies, else a case class's synthetic one.
                let of = match self.last_unapply {
                    Some((at, u)) if at == span => Some(super::infix::Infixed::Method(u)),
                    _ => class.filter(|_| is_case).map(super::infix::Infixed::CaseClass),
                };
                if let (Some(of), Expr::Ident(op)) = (of, ast.expr(path)) {
                    self.check_infix_pattern(path, op, of);
                }
                tp
            }
            Pat::Ctor(path, subs) => self.type_ctor_pattern(path, subs, sty, span),
            Pat::Rest(inner) => {
                self.error_by(crate::source::Group::Parser, span, "a sequence wildcard can only end a sequence pattern");
                self.type_pattern(inner, ERROR)
            }
            Pat::Quote(body) => self.type_quote_pattern(body, sty, span),
            Pat::QuoteType(t) => self.type_quote_type_pattern(t, sty, span),
            Pat::Interp(kind, parts, holes) => {
                let holes = ast.pat_list(holes).to_vec();
                self.interp_pattern(kind, parts, &holes, sty, span)
            }
            Pat::Tuple(subs) => {
                let subs = ast.pat_list(subs).to_vec();
                if subs.iter().any(|&s| matches!(ast.pat(s), Pat::NamedField(..))) {
                    return self.named_tuple_pattern(&subs, sty, span);
                }
                // A named tuple is matched as the tuple it erases to.
                let sty = match self.named_tuple_parts(sty) {
                    Some((_, values)) => self.tuple_type(&values),
                    None => sty,
                };
                let c = self.tuple_class(subs.len());
                if subs.len() > 22 {
                    if let Some(p) = self.xxl_tuple_pattern(c, &subs, sty, span) {
                        return p;
                    }
                }
                self.class_pattern(c, subs, sty, span)
            }
            Pat::NamedField(_, inner) => {
                self.error(span, "a named pattern is only allowed in a tuple or constructor pattern");
                self.type_pattern(inner, ERROR)
            }
            Pat::Alt(alts) => {
                let gadt_mark = self.gadt.len();
                // What every alternative establishes holds for the case.
                let mut common: Option<Vec<(TParamId, TypeId, i8)>> = None;
                let mut items = Vec::new();
                self.pattern_alternatives.push(self.body_depth);
                for &a in ast.pat_list(alts).to_vec().iter() {
                    items.push(self.type_pattern(a, sty));
                    let added: Vec<_> = self.gadt.drain(gadt_mark..).collect();
                    common = Some(match common.take() {
                        None => added,
                        Some(c) => c.into_iter().filter(|e| added.iter().any(|a| a.0 == e.0 && a.2 == e.2 && self.same_type(a.1, e.1))).collect(),
                    });
                }
                self.pattern_alternatives.pop();
                self.gadt.extend(common.unwrap_or_default());
                let l = self.prog.pat_lists.push_slice(&items);
                self.prog.add_pat(TPat::Alt(l))
            }
        }
    }

    /// `C(p, q)` and `a C b`: a case class's, or an extractor's through its `unapply` (`Typer.typedUnApply`).
    fn type_ctor_pattern(&mut self, path: ExprId, subs: crate::ast::ListRef, sty: TypeId, span: Span) -> TPatId {
        let ast = self.cur_ast();
        let subs_list = ast.pat_list(subs).to_vec();
        let class = self.pattern_class(path, false);
        // `case Array(a, b)` of a value that is no array by its type takes an array of
        // any kind, which the parameter of scala-library's `unapplySeq` cannot say.
        if class == Some(self.b.array) && self.base_type(sty, self.b.array).is_none() {
            return self.seq_pattern(self.b.array, subs_list, sty, span);
        }
        // A class that is no case class may still have an `unapply` in its companion.
        let is_case = class.map_or(false, |c| self.syms.class(c).mods & crate::ast::mods::CASE != 0 || self.syms.class(c).kind == ClassKind::EnumCase);
        if !is_case {
            if let Some(p) = self.extractor_pattern(path, &subs_list, sty, span, None) {
                return p;
            }
        }
        // A case class's companion applies its own `unapply` where `select_unapply` takes
        // it over the synthetic one, which reads the fields.
        if let Some(c) = class.filter(|_| is_case) {
            match self.companion_own_unapply(c, path, sty, span) {
                Some(Some(chosen)) => {
                    if let Some(p) = self.extractor_pattern(path, &subs_list, sty, span, Some(chosen)) {
                        return p;
                    }
                }
                Some(None) => {}
                None => {
                    for &s in subs_list.iter() {
                        self.type_pattern(s, ERROR);
                    }
                    return self.prog.add_pat(TPat::Wildcard);
                }
            }
        }
        let Some(c) = class.or_else(|| self.pattern_class(path, true)) else {
            for &s in subs_list.iter() {
                self.type_pattern(s, ERROR);
            }
            return self.prog.add_pat(TPat::Wildcard);
        };
        if self.is_seq_pattern_class(c) {
            return self.seq_pattern(c, ast.pat_list(subs).to_vec(), sty, span);
        }
        let written = self.pattern_prefix(path, c);
        self.class_pattern_through(c, ast.pat_list(subs).to_vec(), sty, written, span)
    }

    /// The class an alias of a library stands for (`scala.::` for `collection.immutable.::`).
    fn aliased_class(&mut self, a: AliasId) -> Option<ClassId> {
        self.complete_alias(a);
        let rhs = self.syms.aliases[a.idx()].rhs;
        let head = match self.types.get(rhs) {
            Type::Lambda(_, body) => body,
            _ => rhs,
        };
        match self.types.get(head) {
            Type::Class(c, _) | Type::Ctor(c) => Some(c),
            _ => None,
        }
    }

    /// The field types of a case class or tuple instance; of one through a prefix (`a.Nest.I`), as
    /// seen from it (dotty's `Space.signature`, the extractor's result a member of the
    /// scrutinee's type).
    pub(super) fn class_field_types(&mut self, t: TypeId) -> Option<Vec<TypeId>> {
        let (prefix, t) = match self.types.get(t) {
            Type::Nested(p, inner) => (Some(p), inner),
            _ => (None, t),
        };
        let Type::Class(c, args) = self.types.get(t) else { return None };
        self.complete_class(c);
        let info = self.syms.class(c);
        if info.mods & mods::CASE == 0 || info.kind == ClassKind::Object {
            return None;
        }
        let mut params: Vec<TypeId> = info.ctor.first()?.params.iter().map(|p| p.ty).collect();
        if params.is_empty() {
            return None;
        }
        if args != EMPTY_LIST {
            let subst: Subst = info.tparams.iter().copied().zip(self.types.items(args).iter().copied()).collect();
            params = params.iter().map(|&p| self.types.subst(p, &subst)).collect();
        }
        if let Some(prefix) = prefix {
            params = params.iter().map(|&p| self.outer_seen_from(p, prefix, c)).collect();
        }
        Some(params)
    }

    /// A pattern that can fail against `sty` is an error in a generator written without `case`
    /// and a warning in a pattern val, as in Scala 3.8 (dotty's `Checking.checkIrrefutable`): the
    /// first part that can fail is reported with its own type and the scrutinee type it is
    /// matched against, at that part in a generator (a typed pattern at its type), at the
    /// right-hand side (`rhs`) in a val.
    pub fn check_irrefutable(&mut self, tp: TPatId, pat: PatId, sty: TypeId, rhs: Option<Span>) {
        use crate::source_version::{rewrite_notice, Migration, SourceVersion};
        // The unit's source version (`Feature.sourceVersion`): a language import's, else the build's.
        let source = self.cur_ast().source_version;
        // Before 3.2 nothing is checked (`recur`'s `!sourceVersion.isAtLeast(`3.2`)`).
        if sty == ERROR || !source.is_at_least(SourceVersion::V3_2) {
            return;
        }
        let sty = self.erased_named_tuple(sty);
        let at = self.cur_ast().pat_spans[pat.idx()];
        let Some((pat_ty, part_sty, part_at, extractor, singleton)) = self.refutable_part(tp, sty, Some(pat), at) else { return };
        // dotty's `checkIrrefutable`: a refutable extractor, or a pattern whose type the right
        // side's does not conform to, with the fix for a definition or a generator.
        let message = match &extractor {
            Some(name) if name.is_empty() => "pattern binding uses refutable extractor".to_string(),
            Some(name) => format!("pattern binding uses refutable extractor `{}`", name),
            None => {
                // The right side's type widened where the pattern's is no singleton (`reportedPt.widen`): `x` of
                // `{ val x = o; x }` reads as its `Option[Int]`, a generator's `x$1` as its element's type, and kept
                // where it is (`(K : Int)`, `(1 : Int)`, `O.type`, `null`'s): `(x$1 : Int)`.
                let part_sty = if singleton { part_sty } else { self.widen_type(part_sty) };
                let mark = self.snapshot();
                let narrows = self.is_sub(pat_ty, part_sty);
                self.rollback(&mark);
                let problem = if narrows { "is more specialized than" } else { "does not match" };
                format!("pattern's type {} {} the right hand side expression's type {}", self.show(pat_ty), problem, self.show(part_sty))
            }
        };
        let usage = if extractor.is_some() { "this usage" } else { "the narrowing" };
        let since_3_8 = source.is_at_least(SourceVersion::V3_8);
        let (fix, addendum, version) = match rhs {
            Some(_) if since_3_8 => ("adding `.runtimeChecked` after the expression", "may result in a MatchError at runtime", "3.8-migration"),
            Some(_) => ("adding `: @unchecked` after the expression", "may result in a MatchError at runtime", "3.2-migration"),
            None => ("adding the `case` keyword before the full pattern", "will result in a filtering for expression (using `withFilter`)", "3.2-migration"),
        };
        let msg = format!(
            "{}\n\nIf {} is intentional, this can be communicated by {},\nwhich {}.{}",
            message, usage, fix, addendum, rewrite_notice("This patch", version)
        );
        // `report.errorOrMigrationWarning` over `MigrationVersion.ForComprehensionUncheckedPathDefs`
        // (a warning from 3.2, an error from `future`) for a definition, `ForComprehensionPatternWithoutCase`
        // (from 3.2, an error from 3.4) for a generator; the error's own migration version warns.
        let row = if rhs.is_some() { Migration::ForComprehensionUncheckedPathDefs } else { Migration::ForComprehensionPatternWithoutCase };
        let span = match rhs {
            // A refutable extractor's spans the pattern and the right side.
            Some(rhs) if extractor.is_some() => Span { start: at.start, end: rhs.end.max(at.end) },
            Some(rhs) => rhs,
            None => part_at,
        };
        self.migration(row, span, msg, crate::warnings::NO_ID);
    }

    /// The first sub-pattern that may fail: the type it asks of its scrutinee, that scrutinee's
    /// type (a component's, as dotty's recursion carries each one's), and where it is written,
    /// read off the written pattern `ast` where the typed one follows its shape (a binder, a
    /// typed pattern, whose type is its place, a tuple or a case class, alternatives), else the
    /// nearest enclosing one's place `at`.
    /// The last field tells whether the pattern's type is a singleton (`isSingleton`), which the message reads.
    fn refutable_part(&mut self, p: TPatId, sty: TypeId, ast: Option<PatId>, at: Span) -> Option<(TypeId, TypeId, Span, Option<String>, bool)> {
        // A component of the type `RuntimeCheckedAnnot` annotates cannot fail, as dotty's `recur`
        // tests `pt.hasAnnotation` on each component it carries (Checking.scala 1141-1144):
        // `unapply(x: Int): Tuple1[Option[Int] @RuntimeChecked]`'s `Some(n)`.
        if self.has_runtime_checked(sty) {
            return None;
        }
        let conforms = |t: &mut Self, target: TypeId| t.irrefutable_conforms(sty, target);
        let written = ast.map(|a| self.cur_ast().pat(a));
        let at = ast.map_or(at, |a| self.cur_ast().pat_spans[a.idx()]);
        let pat = self.prog.pats[p.idx()];
        match pat {
            TPat::Wildcard | TPat::Bind(_, None) => None,
            TPat::Bind(_, Some(inner)) => {
                let written = match written {
                    Some(Pat::Bind(_, Some(i))) => Some(i),
                    _ => None,
                };
                self.refutable_part(inner, sty, written, at)
            }
            TPat::Test(_, t, inner) => {
                if self.types.contains_error(t) {
                    return None;
                }
                // A typed pattern's test is of its type, its inner pattern the one written inside; any other test
                // (a long tuple's `TupleXXL`, a class's) is of the written pattern itself, whose inner one it is.
                let (written_inner, test_at) = match written {
                    Some(Pat::Typed(i, ty)) => (Some(i), self.cur_ast().ty_spans[ty.idx()]),
                    _ => (ast, at),
                };
                if !conforms(self, t) {
                    let singleton = self.is_singleton(t);
                    return Some((t, sty, test_at, None, singleton));
                }
                // A sequence's extractor over what passed the test (`List(a, b)`, the companion's
                // `unapplySeq`) is checked against the tested type, its elements as written.
                if matches!(self.prog.pats[inner.idx()], TPat::Seq(..)) {
                    return self.refutable_part(inner, t, ast, at);
                }
                self.refutable_part(inner, sty, written_inner, at)
            }
            TPat::Class(_, t, _, subs) => {
                if !conforms(self, t) {
                    return Some((t, sty, at, None, false));
                }
                let subs = self.prog.pat_lists[subs.range()].to_vec();
                let written: Vec<Option<PatId>> = match written {
                    Some(Pat::Tuple(l)) | Some(Pat::Ctor(_, l)) => {
                        let l = self.cur_ast().pat_list(l).to_vec();
                        if l.len() == subs.len() { l.into_iter().map(Some).collect() } else { vec![None; subs.len()] }
                    }
                    _ => vec![None; subs.len()],
                };
                // A case class's or a tuple's pattern takes its components through its extractor's
                // inference (`UnapplyArgs` over `unapply[A]` instantiated from the scrutinee).
                let inferred = self.inferred_args(t);
                let fields = self.class_field_types(inferred).unwrap_or_default();
                subs.iter().zip(fields).zip(written).find_map(|((&s, fty), w)| self.refutable_part(s, fty, w, at))
            }
            // A literal has its constant type (`Literal`'s `ConstantType`), a stable reference its path (an `Ident`'s
            // or `Select`'s `TermRef`, an object its module): the pattern fails where the scrutinee's type does not
            // conform to it (`check`). `val E(1) = x` for an `unapply` typed `Some[1]` cannot fail, nor can
            // `for 1 <- List[1](1)`, whose `x$1` is a `(x$1 : 1)`.
            TPat::Equals(e, _) => {
                // `null`'s is `Null` (`pattern's type Null is more specialized than ... String`), no singleton.
                let (pat_ty, singleton) = match self.prog.expr(e) {
                    TExpr::Unit => return None,
                    TExpr::Null => (self.b.t_null, false),
                    _ => match self.literal_of(e) {
                        Some(value) => (self.types.lit(value), true),
                        None => match self.path_of(e) {
                            Some(path) => (path, true),
                            None => (self.prog.type_of(e).unwrap_or(sty), false),
                        },
                    },
                };
                if conforms(self, pat_ty) {
                    return None;
                }
                Some((pat_ty, sty, at, None, singleton))
            }
            TPat::Alt(items) => {
                let items = self.prog.pat_lists[items.range()].to_vec();
                let written: Vec<Option<PatId>> = match written {
                    Some(Pat::Alt(l)) if self.cur_ast().pat_list(l).len() == items.len() => self.cur_ast().pat_list(l).iter().map(|&a| Some(a)).collect(),
                    _ => vec![None; items.len()],
                };
                items.iter().zip(written).find_map(|(&i, w)| self.refutable_part(i, sty, w, at))
            }
            // What cannot fail may still hold a sub-pattern that can (`val P(s: String, n) = x`).
            // A tuple pattern past 22 elements fails where one of its elements' patterns does.
            TPat::Unapply(_, call, inner) if self.irrefutable_pats.contains_key(&p) && self.xxl_tuple_elements(call, inner).is_some() => {
                let items = self.xxl_tuple_elements(call, inner).unwrap_or_default();
                // Each element is checked against what the extraction gives it (`UnapplyArgs(fn.tpe.widen
                // .finalResultType, ..).argTypes`): `TupleXXL.unapplySeq`'s sequence's element type, `Any`, whatever the
                // tuple's components are (scalac refuses `(a1, .., a22, given T)` of a generator at 3.7).
                let elem = self.unapply_seq_element(call);
                let elems = vec![elem; items.len()];
                let written: Vec<Option<PatId>> = match written {
                    Some(Pat::Tuple(l)) if self.cur_ast().pat_list(l).len() == items.len() => self.cur_ast().pat_list(l).iter().map(|&a| Some(a)).collect(),
                    _ => vec![None; items.len()],
                };
                items.iter().zip(elems).zip(written).find_map(|((&s, ety), w)| self.refutable_part(s, ety, w, at))
            }
            // An extractor's own result, as its signature gives it: a product's components keep what
            // annotates them there (`UnapplyArgs` over the extractor as instantiated:
            // `Tuple1[Option[Int] @RuntimeChecked]`'s component).
            TPat::Unapply(_, _, inner) if self.irrefutable_pats.contains_key(&p) => match self.prog.pats[inner.idx()] {
                TPat::Class(_, result, _, subs) => {
                    let subs = self.prog.pat_lists[subs.range()].to_vec();
                    let fields = self.class_field_types(result).unwrap_or_default();
                    subs.iter().zip(fields).find_map(|(&s, fty)| self.refutable_part(s, fty, None, at))
                }
                _ => None,
            },
            // A sequence's extractor cannot fail as an extractor: an `unapplySeq` whose result has an
            // element type (`unapplySeqTypeElemTp`) is irrefutable (`SpaceEngine.isIrrefutable`),
            // however many elements it asks; its patterns are checked against the element type
            // (`UnapplyArgs.argTypes`), the rest's too, which as `elem*` does not match it (scalac
            // warns of `val List(a, rest*) = xs`).
            TPat::Seq(items, rest) => {
                // The selector's path widened: `x$1`'s element type is the sequence.
                let sty = self.widen_type(sty);
                let dealiased = self.dealias(sty);
                let array_elem = match self.types.get(dealiased) {
                    Type::Class(c, args) if c == self.b.array && args != EMPTY_LIST => Some(self.types.items(args)[0]),
                    _ => None,
                };
                let elem = match array_elem {
                    Some(e) => e,
                    None => match self.seq_class().and_then(|seq| self.base_type(sty, seq)).map(|b| self.types.get(b)) {
                        Some(Type::Class(_, args)) if args != EMPTY_LIST => self.types.items(args)[0],
                        _ => return None,
                    },
                };
                // The companion's `unapplySeq[A]` (`List(..)`) takes the element type through its
                // inference, which an annotation at the element's top does not reach.
                let elem = self.inferred_component(elem);
                let items = self.prog.pat_lists[items.range()].to_vec();
                let written: Vec<Option<PatId>> = match written {
                    Some(Pat::Ctor(_, l)) => {
                        let l = self.cur_ast().pat_list(l).to_vec();
                        if l.len() == items.len() + rest.is_some() as usize { l.into_iter().map(Some).collect() } else { vec![None; items.len() + 1] }
                    }
                    _ => vec![None; items.len() + 1],
                };
                if let Some(found) = items.iter().zip(&written).find_map(|(&i, &w)| self.refutable_part(i, elem, w, at)) {
                    return Some(found);
                }
                rest?;
                Some((self.repeated_type(elem), elem, at, None, false))
            }
            // A refutable extractor (`checkIrrefutable`'s `RefutableExtractor`), by its qualifier as
            // written (`E` of `E(x)`).
            TPat::Unapply(..) => {
                let name = match written {
                    Some(Pat::Ctor(path, _)) => {
                        let ast = self.cur_ast();
                        self.source_text(self.env.file, ast.expr_span(path)).to_string()
                    }
                    _ => String::new(),
                };
                Some((sty, sty, at, Some(name), false))
            }
        }
    }

    /// `checkIrrefutable`'s `conforms` (Checking.scala 1131-1134): the scrutinee's type, its names dropped
    /// (`stripNamedTuple`), conforms to the pattern's, or its widening does (`pt.widen ne pt`), the path of a
    /// generator's `x$1` to its element type. A long tuple's extraction (`isTupleXXLExtract`) is its own arm of
    /// `refutable_part`. The comparison leaves no constraint.
    fn irrefutable_conforms(&mut self, sty: TypeId, target: TypeId) -> bool {
        let stripped = self.erased_named_tuple(sty);
        let mark = self.snapshot();
        let ok = self.is_sub(stripped, target);
        self.rollback(&mark);
        if ok {
            return true;
        }
        let widened = self.widen_type(sty);
        widened != sty && self.irrefutable_conforms(widened, target)
    }

    /// `Type.isSingleton` (a `SingletonType` once dealiased): a path (`TermRef`, `ThisType`), a constant
    /// (`ConstantType`), an object's module.
    fn is_singleton(&mut self, t: TypeId) -> bool {
        let t = self.deref(t);
        let t = self.dealias(t);
        match self.types.get(t) {
            Type::Term(_) | Type::Select(..) | Type::This(_) | Type::Lit(_) => true,
            Type::Class(c, _) => self.is_module_class(c),
            _ => false,
        }
    }

    /// The element type of the sequence an `unapplySeq` call's result holds (`Option[Seq[E]]`'s `E`, as
    /// `UnapplyArgs.argTypes` reads its `finalResultType`); `Any` where the result is no such type.
    fn unapply_seq_element(&mut self, call: TExprId) -> TypeId {
        let (TExpr::CallMethod(_, s, _) | TExpr::CallStatic(s, _)) = self.prog.expr(call) else { return ANY };
        let ret = self.sig_of(s).ret;
        let ret = self.dealias(ret);
        let Type::Class(_, args) = self.types.get(ret) else { return ANY };
        let Some(&seq) = self.types.items(args).first() else { return ANY };
        match self.seq_class().and_then(|sc| self.base_type(seq, sc)).map(|b| self.types.get(b)) {
            Some(Type::Class(_, args)) if args != EMPTY_LIST => self.types.items(args)[0],
            _ => ANY,
        }
    }

    /// A type argument as an extractor's inference instantiates it: the comparison records an
    /// annotated argument's underlying type as the variable's bound (`TypeComparer`'s
    /// `AnnotatedType` case on the left), so `List.unapplySeq[Option[Int]]` over a
    /// `List[Option[Int] @RuntimeChecked]` (Checking.scala 1163-1164's `UnapplyArgs`).
    fn inferred_component(&mut self, t: TypeId) -> TypeId {
        let t = self.deref_keeping(t);
        self.types.unannotated(t)
    }

    /// `t` with its type arguments as `inferred_component` gives them.
    fn inferred_args(&mut self, t: TypeId) -> TypeId {
        let t = self.deref_keeping(t);
        match self.types.get(t) {
            Type::Class(c, args) if args != EMPTY_LIST => {
                let items: Vec<TypeId> = self.types.items(args).to_vec();
                let stripped: Vec<TypeId> = items.iter().map(|&a| self.inferred_component(a)).collect();
                if stripped == items { t } else { self.types.class(c, &stripped) }
            }
            _ => t,
        }
    }

    /// The constant a literal pattern's value is (`Constant`), a `Float` the `Double` node its type says it is.
    fn literal_of(&mut self, e: TExprId) -> Option<LitVal> {
        Some(match self.prog.expr(e) {
            TExpr::Int(n) => LitVal::Int(n),
            TExpr::Long(n) => LitVal::Long(n),
            TExpr::Double(d) if self.prog.type_of(e).is_some_and(|t| self.widen_lit(self.canon(t)) == self.b.t_float) => LitVal::Float((d as f32).to_bits()),
            TExpr::Double(d) => LitVal::Double(d.to_bits()),
            TExpr::Char(c) => LitVal::Char(c),
            TExpr::Bool(b) => LitVal::Bool(b),
            TExpr::Str(r) => LitVal::Str(self.interner.intern(&self.prog.strings[r.idx()])),
            _ => return None,
        })
    }

    /// A `Char` scrutinee against `98` and an `Int` one against `'a'` compare as numbers in
    /// Scala; the literal takes the scrutinee's representation.
    fn literal_as(&mut self, te: TExprId, scrut: TypeId) -> TExprId {
        let lit = match self.prog.expr(te) {
            TExpr::Int(n) if scrut == self.b.t_char => TExpr::Char(n as u16),
            TExpr::Char(c) if scrut == self.b.t_int => TExpr::Int(c as i32),
            TExpr::Char(c) if scrut == self.b.t_long => TExpr::Long(c as i64),
            TExpr::Char(c) if scrut == self.b.t_double || scrut == self.b.t_float => TExpr::Double(c as f64),
            TExpr::Int(n) if scrut == self.b.t_float => TExpr::Double(n as f32 as f64),
            _ => return te,
        };
        self.prog.add(lit)
    }

    /// `case Obj` calls `Obj.equals` when the object defines one; without it the comparison is
    /// by identity, as `AnyRef.equals` is.
    fn overrides_equals(&mut self, c: ClassId) -> bool {
        self.complete_class(c);
        let info = self.syms.class(c);
        info.base_types.iter().any(|&(b, _)| self.syms.class(b).members.contains_key(&names::EQUALS))
    }

    /// `case _: x.type` tests identity with `x`; the value and its type, or None for `this.type`
    /// and for paths that are no stable values, which the type test handles.
    fn singleton_pattern(&mut self, ty: crate::ast::TyExprId) -> Option<(TExprId, TypeId)> {
        let ast = self.cur_ast();
        let crate::ast::TyExpr::Singleton(path) = ast.ty(ty) else { return None };
        let name = match ast.ty(path) {
            crate::ast::TyExpr::Name(n) | crate::ast::TyExpr::Select(_, n) => n,
            _ => return None,
        };
        if name == names::THIS {
            let c = self.this_class()?;
            let this = self.this_prefix(c);
            return Some((self.this_ref(c), this));
        }
        let r = self.resolve_type_path(path)?;
        let span = ast.ty_spans[ty.idx()];
        match self.term_callee(r, name, span)? {
            super::apply::Callee::Value(te, t) => Some((te, self.solve_in(t))),
            _ => None,
        }
    }

    /// The static type a binder gets from `x @ pattern`.
    /// What a typed pattern binds: the pattern type, or its intersection with the scrutinee's
    /// where their classes are unrelated (a trait the value may also mix in), as in scalac
    /// (`case o: Constant` on a `TypeRepr` binds a `TypeRepr & Constant`).
    /// The type variables a type pattern binds (`case m: Memoize[a]`), outside an inline match:
    /// each a fresh type parameter in scope for the rest of the case, which the enclosing case
    /// truncates from `case_binders`.
    fn bind_pattern_type_vars(&mut self, ty: crate::ast::TyExprId) -> Vec<(TParamId, TypeId)> {
        let mut names = Vec::new();
        self.collect_type_vars(ty, &mut names);
        names.retain(|&n| self.unbound_type_var_name(n));
        let mut binders = Vec::with_capacity(names.len());
        for n in names {
            let p = self.syms.new_tparam(n, 0);
            self.note_pattern_tparam(p);
            let t = self.types.param(p);
            self.cmp.case_binders.push((n, t));
            // The case's own scope, where the body names the variable as a type.
            if let Some(super::Frame::Locals { tparams, .. }) = self.env.frames.last_mut() {
                tparams.push((n, p));
            }
            binders.push((p, t));
        }
        binders
    }

    /// The bounds a type pattern's variable takes from the type parameter it is an argument of,
    /// as scalac types a pattern's type arguments against their parameters' bounds
    /// (`Typer.typedAppliedTypeTree`): the `t` of `case _: (h *: t)` is a `Tuple`, since `*:`
    /// is `*:[+H, +T <: Tuple]`. A bound over the class's other parameters reads them as
    /// wildcards.
    fn bound_type_vars_by_params(&mut self, binders: &[(TParamId, TypeId)], t: TypeId) {
        if binders.is_empty() {
            return;
        }
        let mut pending = vec![t];
        while let Some(t) = pending.pop() {
            match self.types.get(t) {
                Type::Class(c, args) => {
                    let items = self.types.items(args).to_vec();
                    self.complete_class(c);
                    let params = self.syms.class(c).tparams.clone();
                    for (&a, &param) in items.iter().zip(&params) {
                        pending.push(a);
                        let Type::Param(p) = self.types.get(a) else { continue };
                        if !binders.iter().any(|&(b, _)| b == p) {
                            continue;
                        }
                        let mut upper = self.syms.tparam(param).upper;
                        if self.canon(upper) == ANY {
                            continue;
                        }
                        if self.mentions_tparam_of(upper, Some(&params)) {
                            let wild: Subst = params.iter().map(|&q| (q, WILD)).collect();
                            upper = self.types.subst(upper, &wild);
                        }
                        let current = self.syms.tparam(p).upper;
                        self.syms.tparams[p.idx()].upper = if current == ANY { upper } else { self.types.inter(current, upper) };
                    }
                }
                Type::Union(a, b, _) | Type::Inter(a, b) => pending.extend([a, b]),
                _ => {}
            }
        }
    }

    /// The bounds the scrutinee gives a type pattern's variables: `Memoize[a]` matched against
    /// an `Eval[A1]` makes `a <: A1` (`Eval` is covariant), an invariant position fixes the
    /// variable to the argument, as scalac's GADT reasoning does.
    fn bound_type_pattern_vars(&mut self, binders: &[(TParamId, TypeId)], t: TypeId, sty: TypeId) {
        if binders.is_empty() || self.types.contains_error(t) || self.types.contains_error(sty) {
            return;
        }
        let sty = if self.types.is_path(sty) { self.widen_path(sty) } else { sty };
        let subst: Subst = binders.iter().map(|&(p, _)| (p, self.fresh_var())).collect();
        let with_vars = self.types.subst(t, &subst);
        let mark = self.snapshot();
        let conforms = self.is_sub(with_vars, sty);
        let mut found: Vec<(TParamId, Option<TypeId>, Vec<TypeId>, Vec<TypeId>)> = Vec::new();
        if conforms {
            for (i, &(p, _)) in binders.iter().enumerate() {
                let Type::Var(v) = self.types.get(subst[i].1) else { continue };
                let inst = self.tvars[v].inst.map(|t| self.zonk(t)).filter(|&t| !self.types.has_vars(t) && t != ERROR);
                // `Any` below a variable fixes it, as `Nothing` above it does; the opposite
                // bounds say nothing.
                let bounds = |t: &mut Self, list: Vec<TypeId>, trivial: TypeId| -> Vec<TypeId> {
                    let zonked: Vec<TypeId> = list.into_iter().map(|b| t.zonk(b)).collect();
                    zonked.into_iter().filter(|&b| !t.types.has_vars(b) && b != ERROR && !t.types.same(b, trivial)).collect()
                };
                let (lower, upper) = (self.tvars[v].lower.clone(), self.tvars[v].upper.clone());
                let (lower, upper) = (bounds(self, lower, NOTHING), bounds(self, upper, ANY));
                found.push((p, inst, lower, upper));
            }
        }
        self.rollback(&mark);
        for (p, inst, lower, upper) in found {
            // A lower bound the pattern states (a library body's `Box[? >: String]`) stays: the
            // scrutinee's joins it, and a scrutinee that fixes the variable below
            // it leaves the pattern's bounds, as scalac types the case.
            let stated_lower = self.syms.tparams[p.idx()].lower;
            if let Some(known) = inst {
                if self.canon(stated_lower) != NOTHING {
                    let mark = self.snapshot();
                    let above = self.is_sub(stated_lower, known);
                    self.rollback(&mark);
                    if !above {
                        continue;
                    }
                }
                self.syms.tparams[p.idx()].upper = known;
                self.syms.tparams[p.idx()].lower = known;
                self.gadt.push((p, known, 0));
                continue;
            }
            if let Some(&first) = upper.first() {
                let mut u = first;
                for &b in &upper[1..] {
                    u = self.types.inter(u, b);
                }
                let declared = self.syms.tparams[p.idx()].upper;
                if self.canon(declared) != ANY && !self.is_sub(u, declared) {
                    u = self.types.inter(u, declared);
                }
                self.syms.tparams[p.idx()].upper = u;
                self.gadt.push((p, u, -1));
            }
            if let Some(&first) = lower.first() {
                let mut l = first;
                for &b in &lower[1..] {
                    l = self.lub(l, b);
                }
                if self.canon(stated_lower) != NOTHING {
                    l = self.lub(stated_lower, l);
                }
                self.syms.tparams[p.idx()].lower = l;
                self.gadt.push((p, l, 1));
            }
        }
    }

    /// The wildcard arguments of a type pattern that the scrutinee fixes: `case r: Const[_]`
    /// on an `A => B` is a `Const[B]` when `Const[X] extends (Any => X)`, as scalac infers
    /// them. An argument the scrutinee says nothing about stays a wildcard. A library body's
    /// pattern binds its wildcards as type variables of the case.
    fn infer_type_pattern_args(&mut self, t: TypeId, sty: TypeId) -> TypeId {
        let Type::Class(c, args) = self.types.get(t) else { return t };
        let items: Vec<TypeId> = self.types.items(args).to_vec();
        if !items.iter().any(|&a| self.canon(a) == WILD) || self.types.contains_error(sty) {
            return t;
        }
        let (solved, conforms, fixed_below) = self.solve_pattern_class_bounded(c, items.len(), sty);
        let fixed: Vec<TypeId> = items
            .iter()
            .zip(&solved)
            .enumerate()
            .map(|(i, (&a, &s))| if self.canon(a) == WILD && conforms && (self.canon(s) != ANY || fixed_below[i]) && !self.types.has_vars(s) { s } else { a })
            .collect();
        self.types.class(c, &fixed)
    }

    fn pattern_binding_type(&mut self, sty: TypeId, t: TypeId) -> TypeId {
        if self.types.contains_error(t) || self.types.contains_error(sty) {
            return t;
        }
        // A scrutinee of an abstract type (`b: U` met by `case f: SttpFile`) binds `SttpFile &
        // U`, as scalac types the binder `body.tpe & pt` where the pattern's type does not
        // conform to it.
        let scrut = self.deref(sty);
        if matches!(self.types.get(scrut), Type::Param(_) | Type::Member(..) | Type::AppMember(..) | Type::Decl(_)) {
            let mark = self.snapshot();
            let conforms = self.is_sub(t, sty) && self.trail.len() == mark.at();
            self.rollback(&mark);
            return if conforms { t } else { self.types.mk(Type::Inter(t, sty)) };
        }
        // Over a union each part binds its own: itself where it conforms to the pattern's
        // type, the pattern's type and it otherwise (`B & A | B2` for `case b: B` over an
        // `A | B2`), as scalac's `&` distributes over a union.
        if let Type::Union(..) = self.types.get(scrut) {
            let mut parts = Vec::new();
            self.union_parts(scrut, &mut parts, 16);
            let mut bound: Vec<TypeId> = Vec::new();
            for p in parts {
                let mark = self.snapshot();
                let conforms = self.is_sub(p, t) && self.trail.len() == mark.at();
                self.rollback(&mark);
                // A part no value of the pattern's type can be (`String` for `case i: Int`)
                // binds nothing, as scalac's `&` of two disjoint classes is empty.
                let part = match conforms {
                    true => p,
                    false if self.disjoint_classes_of(p, t) => continue,
                    false => self.pattern_binding_type(p, t),
                };
                bound.push(part);
            }
            // A part below another is absorbed by it (`Shape & Greeter | Shape` is `Shape`), as
            // scalac's union simplifies.
            let mut kept: Vec<TypeId> = Vec::new();
            for (i, &p) in bound.iter().enumerate() {
                let up = self.canon(p);
                let absorbed = bound.iter().enumerate().any(|(j, &q)| {
                    let uq = self.canon(q);
                    if i == j || (uq == up && j > i) {
                        return false;
                    }
                    let mark = self.snapshot();
                    let below = self.is_sub(p, q) && self.trail.len() == mark.at();
                    self.rollback(&mark);
                    below && (uq != up)
                });
                if !absorbed && !kept.iter().any(|&k| self.same_type(k, up)) {
                    kept.push(p);
                }
            }
            let kind = match self.types.get(t) {
                Type::Union(_, _, k) => k,
                _ => UnionKind::Hard,
            };
            return kept.into_iter().reduce(|a, b| self.types.union_as(kind, a, b)).unwrap_or(t);
        }
        let (Some(pc), Some(sc)) = (self.class_of(t), self.class_of(sty)) else { return t };
        self.complete_class(pc);
        self.complete_class(sc);
        let derives = |s: &Self, a: ClassId, b: ClassId| a == b || s.syms.class(a).base_types.iter().any(|&(k, _)| k == b);
        if derives(self, pc, sc) || derives(self, sc, pc) {
            t
        } else {
            // The pattern's type first, as scalac's binder prints it (`B & A` for `case b: B`
            // over an `A`).
            self.types.mk(Type::Inter(t, sty))
        }
    }

    /// The members of a union, its nested unions flattened, `depth` levels down.
    fn union_parts(&mut self, t: TypeId, out: &mut Vec<TypeId>, depth: u32) {
        let t = self.deref(t);
        match self.types.get(t) {
            Type::Union(a, b, _) if depth > 0 => {
                self.union_parts(a, out, depth - 1);
                self.union_parts(b, out, depth - 1);
            }
            _ => out.push(t),
        }
    }

    /// Whether no value is of both types: two classes neither of which derives from the other,
    /// one final or neither a trait.
    fn disjoint_classes_of(&mut self, a: TypeId, b: TypeId) -> bool {
        let (Some(ca), Some(cb)) = (self.class_of(a), self.class_of(b)) else { return false };
        if self.derives_class(ca, cb) || self.derives_class(cb, ca) {
            return false;
        }
        let final_class = |w: &Self, c: ClassId| {
            let info = w.syms.class(c);
            let b = &w.b;
            matches!(info.kind, ClassKind::Object | ClassKind::EnumCase | ClassKind::Builtin) && c != b.any_ref && c != b.any_val || info.mods & crate::ast::mods::FINAL != 0
        };
        let trait_ = |w: &Self, c: ClassId| w.syms.class(c).kind == ClassKind::Trait;
        match (trait_(self, ca), trait_(self, cb)) {
            (false, false) => true,
            (true, true) => false,
            // A final class and a trait it does not extend, where its ancestors are known in full
            // (the lean std's `Integer` is `Serializable` though it does not say so).
            (true, false) => final_class(self, cb) && self.complete_ancestry(cb),
            (false, true) => final_class(self, ca) && self.complete_ancestry(ca),
        }
    }

    fn narrowed_type(&mut self, p: PatId, sty: TypeId) -> TypeId {
        let ast = self.cur_ast();
        match ast.pat(p) {
            Pat::Typed(..) if self.last_typed_pattern.map_or(false, |(q, _)| q == p) => self.last_typed_pattern.unwrap().1,
            Pat::Typed(_, ty) => match self.resolve_type_quiet(ty) {
                Some(t) => self.pattern_binding_type(sty, t),
                None => sty,
            },
            Pat::Ctor(path, _) => match self.pattern_class(path, false) {
                Some(c) => self.instantiate_pattern_class(c, sty).0,
                None => sty,
            },
            // A tuple pattern is its tuple class's (dotty's `typedBind` takes the pattern's type,
            // `Tuple2.unapply`'s parameter where the scrutinee is no tuple): `$1 @ (foo, bar)` over
            // an `Any` binds an `(Any, Any)`, whose `_1` a pattern definition's val reads.
            Pat::Tuple(subs) if subs.len >= 2 && subs.len <= 22 && !ast.pat_list(subs).iter().any(|&s| matches!(ast.pat(s), Pat::NamedField(..))) => {
                let c = self.tuple_class(subs.len as usize);
                self.instantiate_pattern_class(c, sty).0
            }
            _ => sty,
        }
    }

    /// What `x @ Extractor(..)` binds, as scalac's `typedBind` types it: the scrutinee's type
    /// where it conforms to what `unapply` takes, and otherwise the intersection of the two,
    /// the type taken where that is the narrower (`Apply` for an `unapply(t: Apply)` over a
    /// `Tree`, `Apply & T` over a type parameter `T`, `B & A` for unrelated traits). None for a
    /// pattern that is no extractor.
    fn extractor_binding_type(&mut self, tp: TPatId, sty: TypeId) -> Option<TypeId> {
        match self.prog.pats[tp.idx()] {
            TPat::Unapply(..) => Some(self.tag_pats.get(&tp).copied().unwrap_or(sty)),
            TPat::Bind(_, Some(inner)) => self.extractor_binding_type(inner, sty),
            // A tag pattern behind its null test binds the type pattern's type.
            TPat::Test(_, _, inner) if self.tag_pats.contains_key(&inner) => self.tag_pats.get(&inner).copied(),
            TPat::Test(_, taken, inner) if matches!(self.prog.pats[inner.idx()], TPat::Unapply(..)) => {
                if self.types.contains_error(taken) || self.types.contains_error(sty) {
                    return Some(taken);
                }
                let mark = self.snapshot();
                let narrower = self.is_sub(taken, sty) && self.trail.len() == mark.at();
                self.rollback(&mark);
                Some(if narrower { taken } else { self.types.mk(Type::Inter(taken, sty)) })
            }
            _ => None,
        }
    }

    pub fn union_alternatives(&mut self, t: TypeId, out: &mut Vec<TypeId>) {
        let t = self.deref(t);
        if let Type::Union(a, b, _) = self.types.get(t) {
            self.union_alternatives(a, out);
            self.union_alternatives(b, out);
        } else {
            out.push(t);
        }
    }

    /// The type arguments with which `c` conforms to `sty`, and whether it conforms at all.
    pub(crate) fn solve_pattern_class(&mut self, c: ClassId, arity: usize, sty: TypeId) -> (Vec<TypeId>, bool) {
        let (args, conforms, _) = self.solve_pattern_class_bounded(c, arity, sty);
        (args, conforms)
    }

    /// As `solve_pattern_class`, with which arguments a lower bound of `Any` fixed: a
    /// contravariant position of the scrutinee's `Any` (`Read[?, ..]` against a `Chan[Any, ..]`).
    fn solve_pattern_class_bounded(&mut self, c: ClassId, arity: usize, sty: TypeId) -> (Vec<TypeId>, bool, Vec<bool>) {
        // A scrutinee of a singleton type (`x$1.type`, a match on a field) is tested at its
        // widened type.
        let sty = if self.types.is_path(sty) { self.widen_path(sty) } else { sty };
        let first_var = self.tvars.len();
        let vars: Vec<TypeId> = (0..arity).map(|_| self.fresh_var()).collect();
        let class_ty = self.applied_class(c, &vars);
        let class_ty = match self.scrutinee_prefix(c, sty) {
            Some(p) => self.nested_type(p, class_ty),
            None => class_ty,
        };
        let mark = self.snapshot();
        let conforms = self.is_sub(class_ty, sty);
        if !conforms {
            self.rollback(&mark);
        }
        let fixed_below: Vec<bool> = vars
            .iter()
            .map(|&v| match self.types.get(v) {
                Type::Var(v) => {
                    let lower = self.tvars[v].lower.clone();
                    lower.into_iter().any(|l| {
                        let l = self.zonk(l);
                        self.canon(l) == ANY
                    })
                }
                _ => false,
            })
            .collect();
        // Against a scrutinee that leaves its arguments to the enclosing method's parameters
        // (`Tree[X]`), a parameter of the class that nothing fixes is a fresh abstract type
        // (scalac's `C$1`), which the case's GADT constraint names: `X` is `List[C$1]` in
        // `case Node(x)` for a `Node[C] extends Tree[List[C]]`, and no `List[String]`.
        let fresh_abstract = !conforms && self.gadt_open && self.leaves_param(sty);
        let mut fresh: Vec<(TParamId, TParamId)> = Vec::new();
        for v in first_var..self.tvars.len() {
            let info = &self.tvars[v];
            let unconstrained = info.inst.is_none() && info.lower.is_empty() && info.upper.is_empty();
            let own_index = (v - first_var < arity).then_some(v - first_var);
            if let (true, true, Some(i)) = (unconstrained, fresh_abstract, own_index) {
                self.settle_class(c);
                let own = self.syms.class(c).tparams[i];
                let name = self.syms.tparam(own).name;
                let name = self.interner.intern(&format!("{}$1", self.name_str(name)));
                let p = self.syms.new_tparam(name, 0);
                fresh.push((p, own));
                self.tvars[v].inst = Some(self.types.param(p));
            } else if unconstrained {
                self.tvars[v].inst = Some(ANY);
            } else if info.inst.is_none() && info.lower.is_empty() {
                // Only an upper bound is known: the field can be anything below it.
                self.solve_var(self.tvars.id(v));
            } else {
                self.solve_var(self.tvars.id(v));
            }
        }
        let args: Vec<TypeId> = vars.iter().map(|&v| self.zonk(v)).collect();
        // The fresh types keep the declared bounds, over the pattern's own arguments
        // (`B$1 <: A$1`, `A$1 >: String` for `Node[A >: String, B <: A]`).
        if !fresh.is_empty() {
            self.settle_class(c);
            let subst: Subst = self.syms.class(c).tparams.iter().copied().zip(args.iter().copied()).collect();
            for (p, own) in fresh {
                let (lo, hi) = (self.syms.tparam(own).lower, self.syms.tparam(own).upper);
                let (lo, hi) = (self.types.subst(lo, &subst), self.types.subst(hi, &subst));
                self.syms.tparams[p.idx()].lower = lo;
                self.syms.tparams[p.idx()].upper = hi;
            }
        }
        (args, conforms, fixed_below)
    }

    /// Infers the type arguments of a pattern's class from the scrutinee type.
    pub(super) fn instantiate_pattern_class(&mut self, c: ClassId, sty: TypeId) -> (TypeId, Subst) {
        self.instantiate_pattern_class_through(c, sty, None)
    }

    fn instantiate_pattern_class_through(&mut self, c: ClassId, sty: TypeId, written: Option<TypeId>) -> (TypeId, Subst) {
        self.complete_class(c);
        let tparams = self.syms.class(c).tparams.clone();
        // `(String, Boolean) | (Tw, Boolean)` matched by a tuple pattern, or `Option[Int] |
        // Option[String]` by `Some(_)`: a field can come from any alternative the class conforms
        // to, so its sub-pattern is typed against the union of what they give.
        let mut joined: Option<Vec<TypeId>> = None;
        let scrut = self.deref(sty);
        if !tparams.is_empty() && matches!(self.types.get(scrut), Type::Union(..)) {
            let mut alternatives = Vec::new();
            self.union_alternatives(scrut, &mut alternatives);
            for alt in alternatives {
                let (args, conforms) = self.solve_pattern_class(c, tparams.len(), alt);
                if !conforms {
                    continue;
                }
                joined = Some(match joined {
                    Some(j) => j.iter().zip(&args).map(|(&a, &b)| self.types.union(a, b)).collect(),
                    None => args,
                });
            }
        }
        let args = match joined {
            Some(args) => args,
            None => self.solve_pattern_class(c, tparams.len(), sty).0,
        };
        let subst: Subst = tparams.iter().copied().zip(args.iter().copied()).collect();
        let class_ty = self.applied_class(c, &args);
        let class_ty = match written.or_else(|| self.scrutinee_prefix(c, sty)) {
            Some(p) => self.nested_type(p, class_ty),
            None => class_ty,
        };
        (class_ty, subst)
    }

    /// The prefix a pattern's inner class `c` is matched through: the scrutinee's (`h.Foo(x, y)`
    /// or `Foo(x, y)` against an `h.Foo`, an `h.Base` of a case of `Base`), as dotty types the
    /// extractor's parameter through the prefix the scrutinee gives. None where the scrutinee
    /// names no instance of `c`'s owner.
    fn scrutinee_prefix(&mut self, c: ClassId, sty: TypeId) -> Option<TypeId> {
        if !self.is_inner_class(c) {
            return None;
        }
        let sty = self.deref(sty);
        let sty = if self.types.is_path(sty) { self.widen_path(sty) } else { sty };
        let Owner::Class(o) = self.syms.class(c).owner else { return None };
        let found = match self.base_type(sty, c).map(|b| self.types.get(b)) {
            Some(Type::Nested(p, _)) => Some(p),
            _ => match self.types.get(sty) {
                // A child declared elsewhere than its sealed parent (`O.Nest.I` of `O.T`): its
                // prefix through the scrutinee's, `TypeOps.childPrefix`'s walk (`a.Nest`).
                Type::Nested(p, class) => {
                    let k = self.class_of(class)?;
                    if self.syms.class(k).owner == Owner::Class(o) {
                        Some(p)
                    } else {
                        self.child_prefix(p, k, c)
                    }
                }
                _ => None,
            },
        };
        found
    }

    /// A pattern that fixes what the scrutinee type leaves to a type parameter tells what that
    /// parameter is inside the case: `case Key.UserId` with the type `Key[Int]` against a
    /// `Key[T]` makes `T` and `Int` interchangeable there.
    /// Whether the scrutinee type leaves an argument to a type parameter (`Tree[X]`).
    fn leaves_param(&mut self, sty: TypeId) -> bool {
        let scrut = self.deref(sty);
        let Type::Class(_, sargs) = self.types.get(scrut) else { return false };
        (0..self.types.items(sargs).len()).any(|i| {
            let s = self.deref(self.types.items(sargs)[i]);
            matches!(self.types.get(s), Type::Param(_))
        })
    }

    fn refine_gadt(&mut self, pat_ty: TypeId, sty: TypeId) {
        let scrut = self.deref(sty);
        let Type::Class(sc, sargs) = self.types.get(scrut) else { return };
        if sargs == EMPTY_LIST || !self.gadt_open || !self.leaves_param(sty) {
            return;
        }
        let Some(base) = self.base_type(pat_ty, sc) else { return };
        let Type::Class(_, pargs) = self.types.get(base) else { return };
        for i in 0..self.types.items(sargs).len().min(self.types.items(pargs).len()) {
            let s = self.deref_canonical(self.types.items(sargs)[i]);
            let Type::Param(p) = self.types.get(s) else { continue };
            let known = self.zonk(self.types.items(pargs)[i]);
            self.settle_class(sc);
            self.unmade_read(sc, self.types.items(sargs).len());
            let variance = self.syms.tparam(self.syms.class(sc).tparams[i]).variance;
            let uk = self.canon(known);
            let says_nothing = (variance == 1 && uk == NOTHING) || (variance == -1 && uk == ANY);
            if uk == s || known == ERROR || says_nothing || self.types.has_vars(known) {
                continue;
            }
            self.gadt.push((p, known, variance));
        }
    }

    /// `List`, `Seq`, `Vector`, `Array` and the other sequence classes without a constructor
    /// pattern of their own; `::` keeps its case-class pattern.
    pub(crate) fn is_seq_pattern_class(&mut self, c: ClassId) -> bool {
        if c == self.b.array {
            return true;
        }
        // Completing the class enters `Seq`'s file when the class extends it.
        self.complete_class(c);
        let Some(seq) = self.seq_class() else { return false };
        // scala-library's `collection.Seq` (`case collection.Seq(a, b)` of http4s' `Rfc3986`)
        // is a base of the `Seq` the std binds, of the same name.
        self.complete_class(seq);
        let seq_name = self.syms.class(seq).name;
        let general = self.syms.class(seq).base_types.iter().map(|&(b, _)| b).find(|&b| b != seq && self.syms.class(b).name == seq_name);
        let info = self.syms.class(c);
        info.mods & mods::CASE == 0 && info.base_types.iter().any(|&(b, _)| b == seq || Some(b) == general)
    }

    /// The `unapply` of the case class `c`'s companion that a constructor pattern applies:
    /// `Some(None)` for the synthetic one (a companion without its own, or one `select_unapply`
    /// passes over), `Some(Some(m))` for the companion's method `m`, `None` where the selection
    /// failed and said so. The companion is the one `path` names, through its prefix where it has
    /// one (`Product.Extraction` in a class deriving the cake), which the selection sees its
    /// members from, as dotty selects `unapply` on the qualifier (`trySelectUnapply`).
    fn companion_own_unapply(&mut self, c: ClassId, path: ExprId, sty: TypeId, span: Span) -> Option<Option<SymId>> {
        let Some(companion) = self.syms.class(c).companion else { return Some(None) };
        // The companion the typer made declares no `unapply`: the synthetic one stands.
        if self.syms.class(companion).made_companion && self.syms.class(companion).def.is_none() {
            return Some(None);
        }
        let companion_ty = self.types.class(companion, &[]);
        let Some((unapply, owner_ty)) = self.find_member(companion_ty, names::UNAPPLY) else { return Some(None) };
        let prefix = {
            let mark = self.attempt();
            let (_, named) = self.type_expr(path, None);
            self.retract(mark);
            match self.types.get(named) {
                Type::Nested(p, _) => Some(p),
                _ => None,
            }
        };
        match self.select_unapply(unapply, owner_ty, Some((c, prefix)), sty, span)? {
            super::overload::Unapply::Synthetic => Some(None),
            super::overload::Unapply::Method(m) => Some(Some(m)),
        }
    }

    /// A class pattern's test of a scrutinee that does not conform to the class, judged as a
    /// typed pattern's is (`check_sensical_test`): dotty's pattern matcher tests a constructor
    /// pattern's class, which `TypeTestsCasts.checkSensical` judges at erasure, never the typer.
    fn check_related(&mut self, class_ty: TypeId, sty: TypeId, span: Span) {
        // The common pattern, a class deriving from the scrutinee's (a sealed parent's case):
        // some value passes its test, whatever `checkSensical` would ask first.
        let (scrut, tested) = (self.deref(sty), self.deref(class_ty));
        if let (Type::Class(f, _), Type::Class(t, _)) = (self.types.get(scrut), self.types.get(tested)) {
            if self.syms.class(f).kind != ClassKind::Opaque && self.derives_class(t, f) {
                return;
            }
        }
        let mark = self.snapshot();
        let conforms = self.is_sub(sty, class_ty);
        self.rollback(&mark);
        if !conforms {
            self.check_sensical_test(class_ty, sty, span);
        }
    }

    /// `List(a, b)`, `Seq(x, rest*)`, `Array(k, v)`: the class test, then a length check and the
    /// elements, which the runtime's `$seqPat` reads from the sequence's iterator.
    fn seq_pattern(&mut self, c: ClassId, subs: Vec<PatId>, sty: TypeId, span: Span) -> TPatId {
        let _ = self.cur_ast();
        let scrut = self.deref(sty);
        let class_ty = match self.base_type(scrut, c) {
            Some(t) => t,
            None => self.instantiate_pattern_class(c, sty).0,
        };
        let elem = match self.types.get(class_ty) {
            Type::Class(_, args) if args != EMPTY_LIST => self.types.items(args)[0],
            _ => ANY,
        };
        self.check_related(class_ty, sty, span);
        let mark = self.snapshot();
        let always = self.is_sub(sty, class_ty);
        self.rollback(&mark);
        let test = if always { self.prog.add_test(TypeTest::Always) } else { self.test_for(class_ty, sty, span, true) };
        let seq_ty = match self.seq_class() {
            Some(seq) => self.applied_class(seq, &[elem]),
            None => ERROR,
        };
        let seq = self.seq_elements_pattern(seq_ty, &subs);
        if self.capturing() {
            self.capture_pat(seq, PatForm::Seq(class_ty));
        }
        self.prog.add_pat(TPat::Test(test, class_ty, seq))
    }

    /// `case (a1, ..., an)` past 22 elements, on scalac's TupleXXL: the scrutinee tested as one,
    /// `TupleXXL.unapplySeq` and the elements matched as a sequence of exactly `n`, each against
    /// its element's type. Over a tuple type of that arity the pattern is irrefutable where the
    /// sub-patterns are, as a tuple pattern is.
    fn xxl_tuple_pattern(&mut self, c: ClassId, subs: &[PatId], sty: TypeId, span: Span) -> Option<TPatId> {
        self.tuple_xxl_module()?;
        let (class_ty, _) = self.instantiate_pattern_class(c, sty);
        self.check_related(class_ty, sty, span);
        let elems: Vec<TypeId> = match self.types.get(class_ty) {
            Type::Class(_, args) if self.types.items(args).len() == subs.len() => self.types.items(args).to_vec(),
            _ => vec![ANY; subs.len()],
        };
        let mut items = Vec::with_capacity(subs.len());
        for (&p, &ety) in subs.iter().zip(&elems) {
            items.push(self.type_pattern(p, ety));
        }
        self.xxl_elements_pattern(class_ty, &items, sty, span)
    }

    /// The pattern of `xxl_tuple_pattern` over element patterns already typed, for the tuple
    /// type `class_ty`; a named tuple's comes here too.
    pub(super) fn xxl_elements_pattern(&mut self, class_ty: TypeId, items: &[TPatId], sty: TypeId, span: Span) -> Option<TPatId> {
        let module = self.tuple_xxl_module()?;
        let xxl = self.syms.class(module).companion?;
        let xxl_ty = self.types.class(xxl, &[]);
        let test = self.test_for(xxl_ty, sty, span, true);
        let scrut = self.fresh_local("u", xxl_ty, span);
        let arg = self.prog.add(TExpr::Local(scrut));
        self.prog.set_type(arg, xxl_ty);
        let recv = self.prog.add(TExpr::Module(module));
        let recv_ty = self.types.class(module, &[]);
        let lists = vec![super::apply::ArgList { args: vec![super::apply::ArgSrc::Typed(arg, xxl_ty)], using: false, span, fun: super::apply::ArgList::NO_FUN }];
        let (call, _) = self.apply_member(recv, recv_ty, names::UNAPPLY_SEQ, None, lists, span, None);
        let some = self.std_class("Some")?;
        self.complete_class(some);
        let field = self.syms.class(some).ctor.first().and_then(|cl| cl.params.first()).map(|p| p.sym)?;
        let l = self.prog.pat_lists.push_slice(items);
        let seq = self.prog.add_pat(TPat::Seq(l, None));
        if self.capturing() {
            self.capture_pat(seq, PatForm::Elements);
        }
        let seq_ty = match self.seq_class() {
            Some(sc) => self.applied_class(sc, &[ANY]),
            None => ERROR,
        };
        let some_ty = self.applied_class(some, &[seq_ty]);
        let fl = self.prog.syms(&[field]);
        let pl = self.prog.pat_lists.push_slice(&[seq]);
        let inner = self.prog.add_pat(TPat::Class(some, some_ty, fl, pl));
        let pat = self.prog.add_pat(TPat::Unapply(scrut, call, inner));
        let mark = self.snapshot();
        let total = self.is_sub(sty, class_ty);
        self.rollback(&mark);
        if total {
            self.irrefutable_pats.insert(pat, ());
        }
        Some(self.prog.add_pat(TPat::Test(test, class_ty, pat)))
    }

    /// The element patterns of `xxl_tuple_pattern`'s extraction: an `unapplySeq` of TupleXXL's
    /// companion whose `Some` holds a sequence of exactly the elements.
    fn xxl_tuple_elements(&mut self, call: TExprId, inner: TPatId) -> Option<Vec<TPatId>> {
        let TExpr::CallMethod(recv, _, _) = self.prog.expr(call) else { return None };
        let TExpr::Module(m) = self.prog.expr(recv) else { return None };
        // Named, not demanded: a pattern that is no tuple's must not enter TupleXXL's std file.
        let info = self.syms.class(m);
        let runtime = matches!(info.owner, Owner::Package(p) if self.syms.pkg(p).parent == Some(self.b.scala_pkg) && self.name_str(self.syms.pkg(p).name) == "runtime");
        if !runtime || self.name_str(info.name) != "TupleXXL" {
            return None;
        }
        let TPat::Class(_, _, _, subs) = self.prog.pats[inner.idx()] else { return None };
        let &[seq] = &self.prog.pat_lists[subs.range()] else { return None };
        match self.prog.pats[seq.idx()] {
            TPat::Seq(items, None) => Some(self.prog.pat_lists[items.range()].to_vec()),
            _ => None,
        }
    }

    fn class_pattern(&mut self, c: ClassId, subs: Vec<PatId>, sty: TypeId, span: Span) -> TPatId {
        self.class_pattern_through(c, subs, sty, None, span)
    }

    /// The path a constructor pattern names its class through, as dotty types the extractor
    /// reference and takes the pattern's type from its `unapply`'s parameter (Applications.scala
    /// 1926): the qualifier of `o.I(a, b)`, the value an import selects the name on (`import
    /// b.I; case I(n)` is `b.I`), or the `this` of the enclosing class the bare name is a member
    /// of (`case I(n)` inside `O` is `O.this.I`), whatever the scrutinee's prefix.
    /// The prefix of the object nested in a class that the val `s` holds through a path: `b` of
    /// a `b.I`.
    fn companion_alias_prefix(&self, s: SymId) -> Option<TypeId> {
        let ret = self.syms.sym(s).sig.as_ref()?.ret;
        match self.types.get(ret) {
            Type::Nested(p, k) if matches!(self.types.get(k), Type::Class(o, _) if self.syms.class(o).inner_object.is_some()) => Some(p),
            _ => None,
        }
    }

    fn pattern_prefix(&mut self, path: ExprId, c: ClassId) -> Option<TypeId> {
        if !self.is_inner_class(c) {
            return None;
        }
        let Owner::Class(o) = self.syms.class(c).owner else { return None };
        let p = match self.cur_ast().expr(path) {
            Expr::Select(q, _) => {
                let mark = self.attempt();
                let (te, qty) = self.type_expr(q, None);
                let p = self.path_of(te).or_else(|| self.types.is_path(qty).then_some(qty));
                self.retract(mark);
                p?
            }
            Expr::Ident(name) => match self.lookup_term(name) {
                Some(TermRef::ValueMember(v, _) | TermRef::ValueClass(v, _)) => self.import_value_type(v),
                // The alias an import of a companion from a local value makes (`import b.I`),
                // the companion through the value's path (`b.I`).
                Some(TermRef::Local(s)) if self.companion_alias_prefix(s).is_some() => self.companion_alias_prefix(s)?,
                _ => {
                    let frames: Vec<ClassId> = self.env.frames.iter().rev().filter_map(|f| match f {
                        super::Frame::Class(k) => Some(*k),
                        _ => None,
                    }).collect();
                    let k = frames.into_iter().find(|&k| self.derives_from(k, o))?;
                    self.types.mk(Type::This(k))
                }
            },
            _ => return None,
        };
        self.base_type(p, o).map(|_| p)
    }

    /// A constructor pattern of the class `c` through the prefix `written` names it through, or
    /// the scrutinee's: the fields are members of that occurrence (`o.I`'s `a: A` an `Int` for an
    /// `o: O[Int]`, Applications.scala 60 and 145); where the scrutinee is not known to be one,
    /// the class test takes the outer test (`addOuterTest`): `case b.I(n)` on an `a.I` fails.
    fn class_pattern_through(&mut self, c: ClassId, subs: Vec<PatId>, sty: TypeId, written: Option<TypeId>, span: Span) -> TPatId {
        let pat = self.class_pattern_now(c, subs, sty, written, span);
        self.forward_note_pattern(pat, c, span);
        let TPat::Class(_, class_ty, ..) = self.prog.pats[pat.idx()] else { return pat };
        if !self.is_inner_class(c) {
            return pat;
        }
        let mark = self.snapshot();
        let known = self.is_sub(sty, class_ty);
        self.rollback(&mark);
        if known {
            return pat;
        }
        let class_test = self.prog.add_test(TypeTest::Class(c));
        let test = self.outer_tested(class_test, class_ty, span);
        if test == class_test {
            return pat;
        }
        self.prog.add_pat(TPat::Test(test, class_ty, pat))
    }

    fn class_pattern_now(&mut self, c: ClassId, subs: Vec<PatId>, sty: TypeId, written: Option<TypeId>, span: Span) -> TPatId {
        let (class_ty, subst) = self.instantiate_pattern_class_through(c, sty, written);
        self.refine_gadt(class_ty, sty);
        let info = self.syms.class(c);
        if info.mods & mods::CASE == 0 {
            let msg = format!("{} is not a case class, so it cannot be used as a pattern", self.name_str(info.name));
            self.error(span, msg);
        }
        self.check_related(class_ty, sty, span);
        let mut fields: Vec<ParamSig> = self.syms.class(c).ctor.first().map(|cl| cl.params.clone()).unwrap_or_default();
        // A class nested in a class through a prefix has its fields as members of that
        // occurrence: the enclosing classes' arguments and `this` its prefix's.
        if let Type::Nested(p, _) = self.types.get(class_ty) {
            for f in fields.iter_mut() {
                f.ty = self.outer_seen_from(f.ty, p, c);
            }
        } else if self.class_in_class(c) && fields.iter().any(|f| self.types.has_paths(f.ty)) {
            // Through the enclosing `this`, they name the enclosing instance's members
            // (`FromExpr[A](expr: ExprPromises.this.Expr[A])`), seen where the match stands.
            for f in fields.iter_mut() {
                f.ty = self.seen_from_enclosing_this(f.ty);
            }
        }
        if subs.iter().any(|&s| matches!(self.cur_ast().pat(s), Pat::NamedField(..))) {
            return self.named_class_pattern(c, class_ty, &subst, &fields, &subs, span);
        }
        // `C(a, xs*)` and `C(a, x, y)` for a class whose last parameter is repeated: the
        // patterns past the fixed ones are a sequence pattern over that parameter's sequence.
        if let Some((last, fixed_fields)) = fields.split_last().filter(|(l, f)| l.repeated && subs.len() >= f.len()) {
            let mut field_syms: Vec<SymId> = fixed_fields.iter().map(|f| f.sym).collect();
            let mut sub_pats = Vec::with_capacity(fields.len());
            for (f, &s) in fixed_fields.iter().zip(&subs) {
                let fty = self.types.subst(f.ty, &subst);
                sub_pats.push(self.type_pattern(s, fty));
            }
            let elem = self.types.subst(last.ty, &subst);
            let seq_ty = match self.seq_class() {
                Some(seq) => self.applied_class(seq, &[elem]),
                None => ERROR,
            };
            field_syms.push(last.sym);
            let elements = self.seq_elements_pattern(seq_ty, &subs[fixed_fields.len()..]);
            if self.capturing() {
                self.capture_pat(elements, PatForm::Elements);
            }
            sub_pats.push(elements);
            let fl = self.prog.syms(&field_syms);
            let pl = self.prog.pat_lists.push_slice(&sub_pats);
            return self.prog.add_pat(TPat::Class(c, class_ty, fl, pl));
        }
        // `Right(a, b)` for a class of one field of a tuple type: the patterns match the
        // tuple's elements, as scalac's auto-tupling of the pattern has it.
        if let [field] = fields.as_slice() {
            if subs.len() > 1 {
                let fty = self.types.subst(field.ty, &subst);
                let fty = self.deref(fty);
                if let Type::Class(tc, targs) = self.types.get(fty) {
                    if self.is_tuple_class(tc) && self.types.items(targs).len() == subs.len() {
                        let elem_tys = self.types.items(targs).to_vec();
                        let tuple_fields: Vec<SymId> = self.syms.class(tc).ctor_syms.concat();
                        let mut elem_pats = Vec::with_capacity(subs.len());
                        for (&s, &ety) in subs.iter().zip(&elem_tys) {
                            elem_pats.push(self.type_pattern(s, ety));
                        }
                        let xxl = if elem_tys.len() > 22 { self.xxl_elements_pattern(fty, &elem_pats, fty, span) } else { None };
                        let tuple_pat = match xxl {
                            Some(p) => p,
                            None => {
                                let tfl = self.prog.syms(&tuple_fields);
                                let tpl = self.prog.pat_lists.push_slice(&elem_pats);
                                self.prog.add_pat(TPat::Class(tc, fty, tfl, tpl))
                            }
                        };
                        let fl = self.prog.syms(&[field.sym]);
                        let pl = self.prog.pat_lists.push_slice(&[tuple_pat]);
                        return self.prog.add_pat(TPat::Class(c, class_ty, fl, pl));
                    }
                }
            }
        }
        if fields.len() != subs.len() {
            let msg = format!(
                "wrong number of patterns for {}: expected {}, found {}",
                self.name_str(self.syms.class(c).name),
                fields.len(),
                subs.len()
            );
            // The fields of a case class whose header the parser could not complete are unknown.
            if self.syms.class(c).mods & crate::ast::mods::INCOMPLETE != 0 {
                self.dependent_error(span, msg);
            } else {
                self.error(span, msg);
            }
        }
        let mut field_syms = Vec::with_capacity(subs.len());
        let mut sub_pats = Vec::with_capacity(subs.len());
        for (i, &s) in subs.iter().enumerate() {
            let fty = match fields.get(i) {
                Some(f) => {
                    field_syms.push(f.sym);
                    self.types.subst(f.ty, &subst)
                }
                None => ERROR,
            };
            sub_pats.push(self.type_pattern(s, fty));
        }
        sub_pats.truncate(field_syms.len());
        let fl = self.prog.syms(&field_syms);
        let pl = self.prog.pat_lists.push_slice(&sub_pats);
        self.prog.add_pat(TPat::Class(c, class_ty, fl, pl))
    }

    /// Whether a type pattern of type `t` is over an abstract type, which a `TypeTest` or a
    /// `ClassTag` in scope tests: dotty's `tree.tpt.tpe.dealias` a `TypeRef` whose symbol is no
    /// class, or such a reference applied (`tryWithTypeTest`, Typer.scala 1402 to 1404): a type
    /// parameter, an abstract type member, and an opaque type outside its scope, where its alias
    /// is not seen through.
    pub(super) fn abstract_pattern_type(&mut self, t: TypeId) -> bool {
        let t = self.deref_alias(t);
        match self.types.get(t) {
            Type::Param(_) | Type::AppParam(..) | Type::Member(..) | Type::AppMember(..) | Type::Decl(_) => true,
            Type::Class(c, _) => self.syms.class(c).kind == ClassKind::Opaque && !self.transparent.contains(&c),
            _ => false,
        }
    }

    /// The `TypeTest[S, T]` in scope at a type pattern over the abstract type `t` on a scrutinee
    /// of type `sty`, or else the `ClassTag[T]` (`tagged`, Typer.scala 1395 to 1397), each by a
    /// search alone (`withTag` 1383 to 1393 calls `inferImplicit`, which synthesizes nothing): the
    /// evidence and its type. A failed or ambiguous search is no tag.
    pub(super) fn pattern_tag(&mut self, t: TypeId, sty: TypeId, span: Span) -> Option<(TExprId, TypeId)> {
        let sty = self.zonk(sty);
        let s = if self.types.is_path(sty) { self.widen_path(sty) } else { sty };
        if self.types.has_vars(s) || self.types.contains_error(s) || self.types.contains_error(t) {
            return None;
        }
        if let Some(tt) = self.class_at(&["scala", "reflect", "TypeTest"]) {
            let target = self.applied_class(tt, &[s, t]);
            if let Some(found) = self.resolve_given_search_only(target, span) {
                return Some(found);
            }
        }
        let ct = self.class_at(&["scala", "reflect", "ClassTag"])?;
        let target = self.applied_class(ct, &[t]);
        self.resolve_given_search_only(target, span)
    }

    /// `case t: T` over an abstract `T` with a tag in scope, as `tryWithTypeTest` retypes it
    /// (Typer.scala 1382 to 1404): the extractor pattern `tag.unapply(x)`, whose `Some` holds the
    /// value the inner pattern matches. The binder is a `T`, whatever the scrutinee's type:
    /// scalac's `typedBind` moves it inside the extractor and types it as the extracted value
    /// (Typer.scala 1431 to 1437, `(y : T)` over an abstract scrutinee `S` too).
    fn tag_pattern(&mut self, p: PatId, inner: PatId, t: TypeId, sty: TypeId, span: Span) -> Option<TPatId> {
        let (tag, tag_ty) = self.pattern_tag(t, sty, span)?;
        let (scrut, call) = self.tag_call(tag, tag_ty, sty, span)?;
        let inner_tp = self.type_pattern(inner, t);
        let pat = self.tag_result_pattern(scrut, call, t, inner_tp, sty)?;
        self.last_typed_pattern = Some((p, t));
        Some(pat)
    }

    /// `tag.unapply(u)` for a scrutinee local `u` of type `sty`: the local and the call, typed
    /// as a call of the evidence's own `unapply` is, so that an overriding one is what runs.
    pub(super) fn tag_call(&mut self, tag: TExprId, tag_ty: TypeId, sty: TypeId, span: Span) -> Option<(SymId, TExprId)> {
        let scrut = self.fresh_local("u", sty, span);
        let arg = self.prog.add(TExpr::Local(scrut));
        self.prog.set_type(arg, sty);
        let lists = vec![super::apply::ArgList { args: vec![super::apply::ArgSrc::Typed(arg, sty)], using: false, span, fun: super::apply::ArgList::NO_FUN }];
        let n = self.diags.items.len();
        let (call, rty) = self.apply_member(tag, tag_ty, names::UNAPPLY, None, lists, span, None);
        if self.diags.items.len() > n || rty == ERROR {
            self.drop_reported_since(n);
            return None;
        }
        Some((scrut, call))
    }

    /// The pattern over the result of `tag_call`: a `Some[value]` holding `inner`, behind a
    /// test that the scrutinee (of type `sty`) is not `null`, unless it cannot be, as dotc's
    /// pattern matcher guards an extractor (PatternMatcher.scala 495 to 496, `NonNullTest`): the
    /// evidence's receiver is not evaluated and its `unapply` not called for a `null`. What
    /// `x @ pat` binds is `value`, the type pattern's.
    pub(super) fn tag_result_pattern(&mut self, scrut: SymId, call: TExprId, value: TypeId, inner: TPatId, sty: TypeId) -> Option<TPatId> {
        let some = self.std_class("Some")?;
        self.complete_class(some);
        let field = self.syms.class(some).ctor.first().and_then(|cl| cl.params.first()).map(|p| p.sym)?;
        let some_ty = self.applied_class(some, &[value]);
        let fl = self.prog.syms(&[field]);
        let pl = self.prog.pat_lists.push_slice(&[inner]);
        let result = self.prog.add_pat(TPat::Class(some, some_ty, fl, pl));
        let pat = self.prog.add_pat(TPat::Unapply(scrut, call, result));
        self.tag_pats.insert(pat, value);
        if !self.scrutinee_may_be_null(sty) {
            return Some(pat);
        }
        let non_null = self.prog.add_test(TypeTest::AnyVal);
        Some(self.prog.add_pat(TPat::Test(non_null, sty, pat)))
    }

    /// The test of an abstract type without a tag, as scalac's erased test: TypeTestsCasts.scala
    /// 359 to 360 erases the tested type before `transformIsInstanceOf` (282 to 307), and the
    /// erasure of an abstract type is its upper bound's (TypeErasure.scala 767 to 769): a literal
    /// type's class (773 to 774, the proxy's underlying type), a union's erased lub (815 to 819),
    /// an intersection's erased glb (806 to 813, `erasedGlb` 481 to 482 by `compareErasedGlb`),
    /// an array's class; `Object` is everything but `null`. A composite the program writes as its
    /// pattern keeps its own test (`test_for`'s `Union` and `Inter`); only the bound is erased.
    fn bound_test(&mut self, t: TypeId, hi: TypeId, sty: TypeId, span: Span) -> TestId {
        let hi = self.deref_alias(hi);
        if hi == t || matches!(self.types.get(hi), Type::Any) {
            // Everything but `null`, as the test of `AnyVal` is.
            return self.prog.add_test(TypeTest::AnyVal);
        }
        match self.bound_erasure(hi, 0) {
            Some(super::site::Erased::Of(c, 0)) if c == self.b.any_ref => self.prog.add_test(TypeTest::AnyVal),
            Some(super::site::Erased::Of(c, dims)) => {
                let mut erased = self.types.class(c, &[]);
                for _ in 0..dims {
                    erased = self.applied_class(self.b.array, &[erased]);
                }
                self.test_for(erased, sty, span, true)
            }
            // A bottom type, or a type the erasure cannot follow: its own test.
            _ => self.test_for(hi, sty, span, true),
        }
    }

    /// dotty's erasure of a type (`TypeErasure.apply`, TypeErasure.scala 763 to 819), recursive
    /// through every part, with the classes' own erasures at every step: an abstract type erases
    /// to its upper bound's erasure (767 to 769 and 773 to 779 through `checkedSuperType`, 901
    /// to 902), a path, a literal and a match type to what they stand for, a refinement to its
    /// parent, an opaque type to its underlying type's, a polymorphic function to its function
    /// type's; a union to its parts' erased lub (815 to 819), an intersection to their erased
    /// glb (806 to 813); an array to the array of its element's erasure (`eraseArray`), `Object`
    /// for a generic element; `h *: t` by its arity (`erasePair`); a class as `class_erasure`
    /// erases it. `None` for what has no erasure here (an open variable, an error). The tests of
    /// abstract types (TypeTestsCasts.scala 359 to 360) and the casts (`cast_lowering`) erase
    /// with it; `stable_erasure` keeps its own answer (none for an abstract type) for the
    /// `ClassTag` synthesis, whose eligibility it decides.
    pub(super) fn bound_erasure(&mut self, t: TypeId, depth: u32) -> Option<super::site::Erased> {
        use super::site::Erased;
        if depth > 32 {
            return None;
        }
        let t = self.deref_alias(t);
        let object = Erased::Of(self.b.any_ref, 0);
        match self.types.get(t) {
            Type::Any | Type::Wild => Some(object),
            Type::Nothing => Some(Erased::Nothing(0)),
            Type::Param(p) => {
                let hi = self.syms.tparam(p).upper;
                if self.same_type(hi, t) { Some(object) } else { self.bound_erasure(hi, depth + 1) }
            }
            Type::AppParam(p, args) => match self.app_param_upper(p, args) {
                Some(hi) => self.bound_erasure(hi, depth + 1),
                None => Some(object),
            },
            Type::Member(..) | Type::AppMember(..) | Type::Decl(_) => {
                let (_, hi) = self.member_bounds(t);
                if self.same_type(hi, t) { Some(object) } else { self.bound_erasure(hi, depth + 1) }
            }
            Type::BoundedWild(_, hi) => self.bound_erasure(hi, depth + 1),
            Type::Union(a, b, _) => {
                let (a, b) = (self.bound_erasure(a, depth + 1)?, self.bound_erasure(b, depth + 1)?);
                Some(self.erased_lub(a, b))
            }
            Type::Inter(a, b) => {
                let (a, b) = (self.bound_erasure(a, depth + 1)?, self.bound_erasure(b, depth + 1)?);
                Some(if self.compare_erased(a, b) != std::cmp::Ordering::Greater { a } else { b })
            }
            Type::Class(c, _) if self.syms.class(c).kind == ClassKind::Opaque => match self.opaque_erasure(t) {
                Some(under) => self.bound_erasure(under, depth + 1),
                None => Some(object),
            },
            Type::Class(c, args) if c == self.b.array => {
                let element = *self.types.items(args).first()?;
                if self.generic_array_element(element) {
                    return Some(object);
                }
                let e = self.bound_erasure(element, depth + 1)?;
                Some(e.with_dims(e.dims() + 1))
            }
            Type::Class(c, _) if Some(c) == self.b.cons_tuple => Some(self.pair_erasure(t)),
            Type::Class(c, _) => Some(self.class_erasure(c)),
            Type::Lit(_) => self.bound_erasure(self.widen_lit(t), depth + 1),
            Type::This(c) => Some(self.class_erasure(c)),
            Type::Poly(_, body) => self.bound_erasure(body, depth + 1),
            Type::Refined(parent, _) => self.bound_erasure(parent, depth + 1),
            Type::Rec(body) => self.bound_erasure(body, depth + 1),
            Type::Term(_) | Type::Select(..) | Type::Match(..) | Type::Alias(..) => match self.dependent_underlying(t) {
                Some(u) if !self.same_type(u, t) => self.bound_erasure(u, depth + 1),
                _ => Some(object),
            },
            _ => None,
        }
    }

    /// The erasure of a class (`TypeErasure.eraseNormalClassRef` through `normalizeClass`, and
    /// `Definitions.functionTypeErasure`): the classes of `Definitions.specialErasure` (2173), `Any`,
    /// `AnyVal`, `Singleton` to `Object` and `Tuple` and `NonEmptyTuple` to `Product`; `Unit` and
    /// `scala.runtime.BoxedUnit` to the box of `()`, which `Unit` stands for; a context function to
    /// the function of its arity; a tuple class past 22 elements to `TupleXXL`, its class at run
    /// time; `Null` and `Nothing` to themselves. A function class past 22 parameters is
    /// `FunctionXXL`, which teq's output has no class of: it stays the function class, and every
    /// such class is that one erased class to `erased_conforms` and to the test of a function.
    pub(super) fn class_erasure(&mut self, c: ClassId) -> super::site::Erased {
        use super::site::Erased;
        let b = &self.b;
        if c == b.null {
            return Erased::Null(0);
        }
        if c == b.any_val || c == b.any_ref || matches!(self.types.get(b.t_singleton), Type::Class(k, _) if k == c) {
            return Erased::Of(self.b.any_ref, 0);
        }
        if Some(c) == b.tuple_trait || Some(c) == b.non_empty_tuple {
            return Erased::Of(b.product.unwrap_or(c), 0);
        }
        if c == b.unit || self.is_boxed_unit_class(c) {
            return Erased::Of(self.b.unit, 0);
        }
        if self.is_context_function_class(c) {
            let n = self.syms.class(c).tparams.len() - 1;
            return Erased::Of(self.function_class(n), 0);
        }
        Erased::Of(self.runtime_tuple_class(c), 0)
    }

    /// `scala.runtime.BoxedUnit`, the std's or a jar's.
    fn is_boxed_unit_class(&mut self, c: ClassId) -> bool {
        let info = self.syms.class(c);
        info.kind != ClassKind::Object && self.interner.get(info.name) == "BoxedUnit" && self.class_path(c) == "scala.runtime.BoxedUnit"
    }

    /// The erasure of `h *: t` (`TypeErasure.erasePair`, 940 to 945), by its arity as
    /// `TypeErasure.tupleArity` (85 to 113) counts it: the tuple class of that many elements, up to
    /// 22, `TupleXXL` past them, `Product` where the arity is unknown, as where the chain ends in
    /// a type parameter or in the empty tuple named through scalac's alias `EmptyTuple`, which the
    /// chain keeps as it is spelled (`resolve_declared_type`); a chain ending in
    /// `EmptyTuple.type` is the tuple class already.
    fn pair_erasure(&mut self, t: TypeId) -> super::site::Erased {
        use super::site::Erased;
        let Some(cons) = self.b.cons_tuple else { return Erased::Of(self.b.any_ref, 0) };
        let arity = {
            let w = &*self;
            w.types.cons_arity(t, cons, &|k| w.is_tuple_class(k).then(|| w.syms.class(k).tparams.len()))
        };
        match arity {
            Some(n) if n <= 22 => Erased::Of(self.tuple_class(n), 0),
            Some(n) => {
                let big = self.tuple_class(n);
                Erased::Of(self.runtime_tuple_class(big), 0)
            }
            None => Erased::Of(self.b.product.unwrap_or(self.b.any_ref), 0),
        }
    }

    /// Whether an array of the element type `t` erases to `Object` (`TypeErasure
    /// .isGenericArrayElement`, 319 to 377): an abstract type no JVM array holds every value of,
    /// its bound being `Any`, `AnyVal` or a mix of primitives and references; through a proxy
    /// (a path, a refinement, an opaque type, a literal) what it stands for; a match type by its
    /// cases' results together; an intersection where both parts are, a union where either is.
    fn generic_array_element(&mut self, t: TypeId) -> bool {
        self.generic_array_element_at(t, 0)
    }

    fn generic_array_element_at(&mut self, t: TypeId, depth: u32) -> bool {
        if depth > 32 {
            return false;
        }
        let t = self.deref_alias(t);
        match self.types.get(t) {
            Type::Param(_) | Type::AppParam(..) | Type::Member(..) | Type::AppMember(..) | Type::Decl(_) | Type::BoundedWild(..) | Type::Wild => {
                self.array_upper_bound(t, 0).is_none()
            }
            Type::Class(c, _) if self.syms.class(c).kind == ClassKind::Opaque => match self.opaque_erasure(t) {
                Some(under) => self.generic_array_element_at(under, depth + 1),
                None => false,
            },
            Type::Match(_, m) => {
                let bodies: Vec<TypeId> = self.types.match_info(m).cases.iter().map(|c| c.body).collect();
                let Some(&first) = bodies.first() else { return false };
                let union = bodies[1..].iter().fold(first, |acc, &b| self.types.union(acc, b));
                self.array_upper_bound(union, 0).is_none()
            }
            Type::Refined(parent, _) => self.generic_array_element_at(parent, depth + 1),
            Type::Rec(body) => self.generic_array_element_at(body, depth + 1),
            Type::Term(_) | Type::Select(..) | Type::This(_) | Type::Alias(..) => match self.dependent_underlying(t) {
                Some(u) if !self.same_type(u, t) => self.generic_array_element_at(u, depth + 1),
                _ => false,
            },
            Type::Inter(a, b) => self.generic_array_element_at(a, depth + 1) && self.generic_array_element_at(b, depth + 1),
            Type::Union(a, b, _) => self.generic_array_element_at(a, depth + 1) || self.generic_array_element_at(b, depth + 1),
            _ => false,
        }
    }

    /// The kind of JVM array that holds every value of `t` (`arrayUpperBound` in
    /// `isGenericArrayElement`): `Object`'s or a primitive's, none for `Any` and its kin.
    fn array_upper_bound(&mut self, t: TypeId, depth: u32) -> Option<ClassId> {
        if depth > 32 {
            return None;
        }
        let t = self.deref_alias(t);
        let b = &self.b;
        match self.types.get(t) {
            Type::Class(c, _) if c == b.any_val || matches!(self.types.get(b.t_singleton), Type::Class(k, _) if k == c) => None,
            Type::Class(c, _) if self.is_primitive_class(c) => Some(c),
            Type::Class(..) | Type::Nothing => Some(self.b.any_ref),
            Type::Lit(_) => self.array_upper_bound(self.widen_lit(t), depth + 1),
            Type::Param(p) => {
                let hi = self.syms.tparam(p).upper;
                if self.same_type(hi, t) { None } else { self.array_upper_bound(hi, depth + 1) }
            }
            Type::AppParam(p, args) => {
                let hi = self.app_param_upper(p, args)?;
                self.array_upper_bound(hi, depth + 1)
            }
            Type::Member(..) | Type::AppMember(..) | Type::Decl(_) => {
                let (_, hi) = self.member_bounds(t);
                if self.same_type(hi, t) { None } else { self.array_upper_bound(hi, depth + 1) }
            }
            Type::BoundedWild(_, hi) => self.array_upper_bound(hi, depth + 1),
            Type::Refined(parent, _) => self.array_upper_bound(parent, depth + 1),
            Type::Rec(body) => self.array_upper_bound(body, depth + 1),
            Type::Union(a, b, _) => {
                let (x, y) = (self.array_upper_bound(a, depth + 1), self.array_upper_bound(b, depth + 1));
                if x == y { x } else { None }
            }
            Type::Inter(a, b) => {
                let (x, y) = (self.array_upper_bound(a, depth + 1), self.array_upper_bound(b, depth + 1));
                if x == y { x } else { x.or(y) }
            }
            _ => None,
        }
    }

    /// The test of a scrutinee of type `sty` that conforms to the pattern type `t`, as dotty's
    /// `TypeTestsCasts.transformTypeTest` makes it (TypeTestsCasts.scala 324–360): an intersection
    /// tests both sides (`AndType`), a union each side by its own (`OrType`), the tuple classes by
    /// the runtime's tests whatever the scrutinee (`isInstanceOfTuple`, 336–352), and any other type
    /// by its erasure (`transformIsInstanceOf`): nothing, or that the value is not `null`, where the
    /// scrutinee's type conforms to the erasure (`conforms_to_erasure`), else the erasure's class
    /// test. That test is `Proven` where the scrutinee's erasure conforms to the pattern's: Scala.js's
    /// optimizer, deciding on the erased types (`OptimizerCore` 295, 653), makes it the null test.
    pub(super) fn conforming_test(&mut self, t: TypeId, sty: TypeId, nullable: bool, span: Span, depth: u32) -> TestId {
        let t = self.deref_alias(t);
        if depth < 16 {
            match self.types.get(t) {
                Type::Inter(a, b) => {
                    let (x, y) = (self.conforming_test(a, sty, nullable, span, depth + 1), self.conforming_test(b, sty, nullable, span, depth + 1));
                    return match (self.prog.tests[x.idx()], self.prog.tests[y.idx()]) {
                        (TypeTest::Always, _) => y,
                        (_, TypeTest::Always) => x,
                        _ => self.prog.add_test(TypeTest::And(x, y)),
                    };
                }
                Type::Union(a, b, _) => {
                    let (x, y) = (self.conforming_test(a, sty, nullable, span, depth + 1), self.conforming_test(b, sty, nullable, span, depth + 1));
                    return match (self.prog.tests[x.idx()], self.prog.tests[y.idx()]) {
                        (TypeTest::Always, _) => x,
                        (_, TypeTest::Always) => y,
                        _ => self.prog.add_test(TypeTest::Or(x, y)),
                    };
                }
                _ => {}
            }
        }
        let b = &self.b;
        let tuple = matches!(self.types.get(t), Type::Class(c, _) if [b.tuple_trait, b.non_empty_tuple, b.cons_tuple, b.empty_tuple].contains(&Some(c)));
        if !tuple && self.conforms_to_erasure(sty, t) {
            return self.prog.add_test(if nullable { TypeTest::AnyVal } else { TypeTest::Always });
        }
        self.check_sensical_test(t, sty, span);
        // A scrutinee that conforms to the pattern's type makes its test checkable
        // (`whyUncheckable`'s `X <:< P`): an opaque type or a type argument goes unwarned.
        let test = self.test_for(t, sty, span, true);
        let test = self.outer_tested(test, t, span);
        if self.erasures_conform(sty, t) {
            self.prog.add_test(TypeTest::Proven(test, nullable))
        } else {
            test
        }
    }

    /// Whether the scrutinee's type conforms to the erasure of the pattern's (`tp <:< testType`,
    /// TypeTestsCasts.scala 255–258), as `TypeComparer` compares a type with an erased one: to a
    /// class without type parameters by the scrutinee's base type (`thirdTryNamed`'s
    /// `tryBaseType`), to a Java generic class's raw type by the base type's class
    /// (`JavaDefined`); a Scala generic class's raw type (`Box`, `Tuple2`, `Option`) is a type
    /// constructor no application conforms to, and an array erases to the JVM's array type
    /// (`JavaArrayType`), which no Scala type conforms to (TypeComparer.scala 1119–1122).
    /// A primitive scrutinee is compared as its box (`defn.boxedType(expr.tpe)`, 255), which
    /// conforms to `Object`.
    pub(super) fn conforms_to_erasure(&mut self, sty: TypeId, t: TypeId) -> bool {
        use super::site::Erased;
        match self.bound_erasure(t, 0) {
            Some(Erased::Of(c, 0)) if c == self.b.any_ref && matches!(self.bound_erasure(sty, 0), Some(Erased::Of(k, 0)) if self.is_primitive_class(k)) => true,
            Some(Erased::Of(c, 0)) if self.syms.class(c).tparams.is_empty() => {
                let erased = self.types.class(c, &[]);
                self.frozen_sub(sty, erased)
            }
            Some(Erased::Of(c, 0)) => self.java_defined_class(c) && self.base_type(sty, c).is_some(),
            Some(Erased::Of(..)) => false,
            Some(Erased::Null(d) | Erased::Nothing(d)) => d == 0,
            None => true,
        }
    }

    /// Whether the scrutinee's erasure conforms to the pattern's, as Scala.js's optimizer sees the
    /// test in its erased IR; `true` where either has none here.
    fn erasures_conform(&mut self, sty: TypeId, t: TypeId) -> bool {
        match (self.bound_erasure(sty, 0), self.bound_erasure(t, 0)) {
            (Some(from), Some(to)) => self.erased_sub(from, to),
            _ => true,
        }
    }

    /// Whether `c` is defined in Java (dotty's `JavaDefined`): read from a class file, or the std's
    /// stand-in of a JDK class.
    fn java_defined_class(&mut self, c: ClassId) -> bool {
        self.is_java_class(c) || self.is_java_placeholder(c) || {
            let p = self.package_of_class(c);
            self.jdk_rooted(p)
        }
    }

    /// Whether a value of the scrutinee's type may be `null` at run time: the negation of
    /// dotc's `isNotNull` (Types.scala 384 to 395), which the pattern matcher asks before an
    /// extractor's null test (PatternMatcher.scala 495). A literal type and a value class cannot
    /// be `null`, nor an object; a proxy is its underlying type (an abstract type its upper
    /// bound, a path the type it stands for, an opaque type its underlying type in its scope and
    /// its bound, `Any`, outside); an intersection may be `null` only if both parts may, a union
    /// if either may. Not `Null`'s conformance (`null_conforms`), which asks the lower bound.
    pub(super) fn scrutinee_may_be_null(&mut self, sty: TypeId) -> bool {
        self.may_be_null(sty, 0)
    }

    fn may_be_null(&mut self, t: TypeId, depth: u32) -> bool {
        if depth > 32 {
            return true;
        }
        let t = self.deref_alias(t);
        match self.types.get(t) {
            Type::Lit(_) => false,
            Type::Any => true,
            Type::Class(c, _) if c == self.b.null => true,
            Type::Class(c, _) if self.syms.class(c).kind == ClassKind::Opaque => {
                if self.transparent.contains(&c) {
                    match self.opaque_erasure(t) {
                        Some(under) => self.may_be_null(under, depth + 1),
                        None => true,
                    }
                } else {
                    true
                }
            }
            Type::Class(c, _) => self.syms.class(c).kind != ClassKind::Object && self.is_reference_class(c),
            Type::Union(a, b, _) => self.may_be_null(a, depth + 1) || self.may_be_null(b, depth + 1),
            Type::Inter(a, b) => self.may_be_null(a, depth + 1) && self.may_be_null(b, depth + 1),
            Type::Param(p) => {
                let hi = self.syms.tparam(p).upper;
                self.same_type(hi, t) || self.may_be_null(hi, depth + 1)
            }
            Type::AppParam(p, args) => match self.app_param_upper(p, args) {
                Some(hi) => self.may_be_null(hi, depth + 1),
                None => true,
            },
            Type::Member(..) | Type::AppMember(..) | Type::Decl(_) => {
                let (_, hi) = self.member_bounds(t);
                self.same_type(hi, t) || self.may_be_null(hi, depth + 1)
            }
            Type::Refined(parent, _) => self.may_be_null(parent, depth + 1),
            Type::Rec(body) => self.may_be_null(body, depth + 1),
            Type::Term(_) | Type::Select(..) | Type::This(_) | Type::Match(..) | Type::Alias(..) => match self.dependent_underlying(t) {
                Some(u) if !self.same_type(u, t) => self.may_be_null(u, depth + 1),
                _ => true,
            },
            _ => true,
        }
    }

    /// The path a selection's qualifier type `p` stands for: dotty types a selection on its
    /// qualifier's type widened where the qualifier is no stable member (`TypeAssigner.selectionType`,
    /// `Types.widenIfUnstable`), so `o.x.n.type` over an inline given `x: box.type` is
    /// `o.box.n.type`. A forwarder is stable as its member is (`Namer.addForwarder`).
    pub(super) fn widen_if_unstable(&mut self, p: TypeId) -> TypeId {
        let mut p = p;
        // The types widened so far: a path that comes back to one of them ends the walk.
        let mut seen: Vec<TypeId> = Vec::new();
        loop {
            let (Type::Term(s) | Type::Select(_, s)) = self.types.get(p) else { break };
            let mut member = s;
            while let Some(fwd) = self.syms.forward_of(member) {
                member = fwd.target;
            }
            if self.is_stable_member(member) {
                break;
            }
            let under = self.path_underlying(p);
            let under = self.deref(under);
            if under == p || seen.contains(&under) {
                break;
            }
            seen.push(p);
            p = under;
        }
        p
    }

    /// The path type `t` as dotty's typer holds it: the qualifier of each of its selections
    /// widened where it is no stable member (`widen_if_unstable`).
    pub(super) fn widened_path(&mut self, t: TypeId) -> TypeId {
        match self.types.get(t) {
            Type::Select(p, s) => {
                let q = self.widen_if_unstable(p);
                let q = self.widened_path(q);
                if q == p {
                    t
                } else {
                    self.types.mk(Type::Select(q, s))
                }
            }
            _ => t,
        }
    }

    /// The value of the stable path type `t` as an expression, dotty's `tpd.singleton`: an
    /// unqualified term through the scope (`stable_path_expr`), a selection through its prefix,
    /// kept whole (`other.token`, not the enclosing instance's `token`), a forwarder its
    /// application on the prefix (`forwarder_value`, at `span`), an inline one at the path's
    /// end where `inline_applied` says so (`applies_forwarder`).
    pub(super) fn path_expr(&mut self, t: TypeId, span: Span, inline_applied: bool) -> Option<TExprId> {
        match self.types.get(t) {
            Type::Term(s) => self.stable_path_expr(s, span, inline_applied),
            Type::Select(p, s) => {
                let p = self.widen_if_unstable(p);
                let prefix = self.path_expr(p, span, true)?;
                if self.applies_forwarder(s, inline_applied) {
                    return self.forwarder_value(Some((prefix, p)), s, span);
                }
                let field = self.prog.add(TExpr::Field(prefix, s));
                // The path's `ref`: the class's own parameter accessor on its `this` is an `Ident` (`prefixIsElidable`).
                if let Type::This(c) = self.types.get(p) {
                    self.mark_if_param_ident(c, s, field);
                }
                Some(field)
            }
            Type::This(c) => Some(self.this_ref(c)),
            _ => None,
        }
    }

    /// scalac's check of a pattern's run-time type test (`TypeTestsCasts.checkSensical`, in its
    /// erasure phase): a test of the class `t` erases to that no value of the scrutinee's type
    /// `sty` can pass is an error, "Unreachable case" (E030), beside the space engine's warning.
    /// It fails where every class of the scrutinee (each part of a union, an intersection's
    /// narrower class) derives neither from the tested class nor it from them, and is final or
    /// meets a final class or a class where neither is a trait; primitive and non-primitive
    /// classes, value classes and JavaScript types are left alone, as are a union's parts, the
    /// tests of inlined code and of what no program file wrote. An intersection's parts are each
    /// a test (`case _: (C2 & T)`).
    pub(super) fn check_sensical_test(&mut self, t: TypeId, sty: TypeId, span: Span) {
        if self.dead_case || self.inline.depth > 0 || self.inline.lenient_match > 0 || self.checks_inline_definition() || self.quote.level > 0 || !self.program_source(self.env.file) {
            return;
        }
        let t = self.deref_alias(t);
        let test = match self.types.get(t) {
            Type::Inter(a, b) => {
                self.check_sensical_test(a, sty, span);
                return self.check_sensical_test(b, sty, span);
            }
            Type::Class(c, _) => c,
            // A class named through a path is tested as its class (`TypeTestsCasts`'s `effectiveClass` of the tested type).
            Type::Nested(..) => match self.named_class(t) {
                Some((c, ..)) => c,
                None => return,
            },
            _ => return,
        };
        // The tested type erases as the scrutinee's does, an opaque type to its alias's class.
        let test = if self.syms.class(test).kind == ClassKind::Opaque {
            match self.effective_class(t, 8) {
                Some(c) => c,
                None => return,
            }
        } else {
            test
        };
        // scalac tests the generic tuple types and arrays otherwise (`isInstanceOfTuple`).
        let tuples = [self.b.tuple_trait, self.b.cons_tuple, self.b.non_empty_tuple, self.b.empty_tuple];
        if test == self.b.array || tuples.contains(&Some(test)) {
            return;
        }
        let mut found = Vec::new();
        if !self.erased_classes(sty, &mut found, 8) {
            return;
        }
        let mut why = None;
        for f in found {
            match self.never_passes(f, test) {
                Some(w) => why = why.or(Some(w)),
                None => return,
            }
        }
        // An error of scalac's erasure phase, which does not run after a typer that reported one.
        if let Some(why) = why {
            let shown = self.show(sty);
            let file = self.env.file;
            self.diags.late_error_of(file, span, format!("unreachable case: type {} {}", shown, why), crate::source::PHASE_ERASURE);
        }
    }

    /// Whether a case's written pattern is a wildcard or a binder of one, after which scalac's
    /// pattern matcher drops the cases (not after a type test that always passes, `_: C1` over a
    /// `C1`, `t: Throwable`, which the typing may make a wildcard of).
    pub(super) fn catches_all(&self, p: crate::ast::PatId) -> bool {
        match self.cur_ast().pat(p) {
            Pat::Wildcard | Pat::Bind(_, None) => true,
            Pat::Bind(_, Some(q)) => self.catches_all(q),
            _ => false,
        }
    }

    /// The classes a value of type `t` erases to, one per part of a union, into `out`; `false`
    /// where one is no class the check can judge (an abstract type without a class bound, an
    /// intersection of two classes neither of which derives from the other, a bottom type).
    fn erased_classes(&mut self, t: TypeId, out: &mut Vec<ClassId>, depth: u32) -> bool {
        let Some(depth) = depth.checked_sub(1) else { return false };
        // A written union splits, through an alias as scalac's `dealias`; an abstract type's union
        // bound does not (`effective_class`).
        let t = self.deref(t);
        let t = if matches!(self.types.get(t), Type::Alias(..)) { self.deref_alias(t) } else { t };
        match self.types.get(t) {
            Type::Union(a, b, _) => self.erased_classes(a, out, depth) && self.erased_classes(b, out, depth),
            Type::Inter(a, b) => {
                let (mut l, mut r) = (Vec::new(), Vec::new());
                if !self.erased_classes(a, &mut l, depth) || !self.erased_classes(b, &mut r, depth) {
                    return false;
                }
                for x in l {
                    for &y in &r {
                        match (self.derives_class(x, y), self.derives_class(y, x)) {
                            (true, _) => out.push(x),
                            (_, true) => out.push(y),
                            _ => return false,
                        }
                    }
                }
                true
            }
            Type::Any | Type::Error | Type::Nothing => false,
            _ => match self.effective_class(t, 8) {
                Some(c) if c != self.b.null => {
                    out.push(if c == self.b.any_val { return false } else { c });
                    true
                }
                _ => false,
            },
        }
    }

    /// The class a value of the type `t` erases to, as scalac's `classSymbol` reads a type through
    /// its bounds: of an abstract type its whole upper bound's, of an intersection the operand's
    /// class that derives from the other's and none where neither does (`T <: Parent & Mark` is
    /// not judged, in either order), of a union its join's.
    fn effective_class(&mut self, t: TypeId, depth: u32) -> Option<ClassId> {
        let depth = depth.checked_sub(1)?;
        let t = self.deref(t);
        match self.types.get(t) {
            Type::Inter(a, b) => {
                let (x, y) = (self.effective_class(a, depth)?, self.effective_class(b, depth)?);
                match (self.derives_class(x, y), self.derives_class(y, x)) {
                    (true, _) => Some(x),
                    (_, true) => Some(y),
                    _ => None,
                }
            }
            Type::Param(p) => match self.syms.tparam(p).upper {
                upper if self.canon(upper) == ANY => None,
                upper => self.effective_class(upper, depth),
            },
            Type::AppParam(p, args) => {
                let upper = self.app_param_upper(p, args)?;
                self.effective_class(upper, depth)
            }
            Type::Match(..) | Type::Alias(..) | Type::This(_) | Type::Term(_) | Type::Select(..) | Type::Member(..) | Type::AppMember(..) | Type::Decl(_) | Type::Refined(..) | Type::Rec(_) => {
                let under = self.dependent_underlying(t)?;
                self.effective_class(under, depth)
            }
            // An opaque type is its alias by erasure (`ElimOpaque` runs before `TypeTestsCasts`).
            Type::Class(c, args) if self.syms.class(c).kind == ClassKind::Opaque => {
                self.complete_class(c);
                let info = self.syms.class(c);
                let Some(under) = info.underlying.filter(|&u| !self.same_type(u, t)) else { return self.class_of(t) };
                let subst: Subst = info.tparams.iter().copied().zip(self.types.items(args).iter().copied()).collect();
                let under = self.types.subst(under, &subst);
                self.effective_class(under, depth)
            }
            _ => self.class_of(t),
        }
    }

    /// Whether the class `sub` derives from `sup`, every class of references from `AnyRef`.
    fn derives_class(&mut self, sub: ClassId, sup: ClassId) -> bool {
        let b = &self.b;
        let primitive = [b.int, b.long, b.double, b.byte, b.short, b.float, b.boolean, b.char, b.unit].contains(&sub);
        sub == sup || (sup == self.b.any_ref && !primitive) || {
            self.complete_class(sub);
            self.syms.class(sub).base_types.iter().any(|&(b, _)| b == sup)
        }
    }

    /// Why no value of the class `found` passes a test of the class `test` (scalac's `check` in
    /// `checkSensical`), or `None` where some can or the pair is not one the check judges.
    fn never_passes(&mut self, found: ClassId, test: ClassId) -> Option<String> {
        let primitive = |w: &Self, c: ClassId| {
            let b = &w.b;
            [b.int, b.long, b.double, b.byte, b.short, b.float, b.boolean, b.char, b.unit].contains(&c)
        };
        let value_class = |w: &mut Self, c: ClassId| !primitive(w, c) && (w.syms.class(c).value_class || w.derives_class(c, w.b.any_val));
        let js = |w: &Self, c: ClassId| w.syms.class(c).js != crate::symbols::JsKind::Scala;
        if primitive(self, found) != primitive(self, test) || value_class(self, found) || value_class(self, test) || js(self, found) || js(self, test) {
            return None;
        }
        if self.derives_class(found, test) || self.derives_class(test, found) {
            return None;
        }
        let final_class = |w: &Self, c: ClassId| {
            let info = w.syms.class(c);
            matches!(info.kind, ClassKind::Object | ClassKind::EnumCase) || info.mods & crate::ast::mods::FINAL != 0 || primitive(w, c) || c == w.b.string || c == w.b.array
        };
        let trait_ = |w: &Self, c: ClassId| w.syms.class(c).kind == ClassKind::Trait;
        let tested = format!("{} {}", if trait_(self, test) { "trait" } else { "class" }, self.name_ref(self.syms.class(test).name));
        // A trait against a final class is judged by the final class's ancestors, which the
        // builtin classes and the lean std's declarations of the JDK's list in part (`String`
        // implements `CharSequence`): judged only where they are the program's or a library's.
        let judged = |w: &mut Self, fin: ClassId, other: ClassId| !trait_(w, other) || w.complete_ancestry(fin);
        if final_class(self, found) && judged(self, found, test) {
            Some(format!("is not a subclass of {}", tested))
        } else if (final_class(self, test) && judged(self, test, found)) || (!trait_(self, test) && !trait_(self, found)) {
            Some(format!("and {} are unrelated", tested))
        } else {
            None
        }
    }

    /// Whether every ancestor of `c` is declared in full (the program's, or a library's from its
    /// class files and pickles): none a builtin class or one of the lean std's sources, but `Any`
    /// and `AnyRef`.
    pub(super) fn complete_ancestry(&mut self, c: ClassId) -> bool {
        self.complete_class(c);
        let bases: Vec<ClassId> = self.syms.class(c).base_types.iter().map(|&(b, _)| b).collect();
        bases.into_iter().chain(std::iter::once(c)).all(|b| {
            let info = self.syms.class(b);
            b == self.b.any_ref
                || b == self.b.any_val
                || (info.kind != ClassKind::Builtin && info.def.is_some() && !self.source(info.file).is_std)
                || (info.kind != ClassKind::Builtin && info.def.is_none() && info.file != crate::source::FileId(0) && self.in_jar(info.file))
        })
    }

    /// The run-time test for `t` on a value of type `sty`; a type argument the scrutinee does
    /// not settle and an abstract type cannot be tested, which is a warning unless `@unchecked`.
    fn boxed_kinds(&self, c: ClassId) -> u8 {
        let info = self.syms.class(c);
        let Owner::Package(p) = info.owner else { return 0 };
        let pkg = if self.pkg_is(p, "java.lang") {
            "java.lang"
        } else if self.pkg_is(p, "java.io") {
            "java.io"
        } else {
            return 0;
        };
        crate::tir::boxed::ancestor(pkg, self.interner.get(info.name))
    }

    /// A box of `java.lang` is tested as its primitive is (`case _: Int`), its values being the
    /// primitives on JavaScript and in the interpreter and its class the JVM's box there.
    fn box_test(&mut self, c: ClassId) -> Option<TypeTest> {
        let info = self.syms.class(c);
        let Owner::Package(p) = info.owner else { return None };
        if !self.pkg_is(p, "java.lang") {
            return None;
        }
        let test = match self.interner.get(info.name) {
            "Integer" => TypeTest::Int,
            "Long" => TypeTest::Long,
            "Short" => TypeTest::Short,
            "Byte" => TypeTest::Byte,
            "Float" => TypeTest::Float,
            "Double" => TypeTest::Number,
            "Boolean" => TypeTest::Bool,
            "Character" if self.jvm || self.interp => TypeTest::Char,
            "Character" => TypeTest::Str,
            _ => return None,
        };
        Some(test)
    }

    /// On JavaScript the box of a primitive is the primitive, a JS string, number, bigint or
    /// boolean, so the test of a class the box extends (`CharSequence`, `Comparable`, `Number`)
    /// takes the primitive by its kind too, as Scala.js tests an ancestor of a hijacked class.
    fn boxed_test(&mut self, c: ClassId, test: TypeTest) -> TypeTest {
        let kinds = if self.jvm || self.interp { 0 } else { crate::tir::boxed::on_js(self.boxed_kinds(c)) };
        if kinds == 0 {
            return test;
        }
        let mut boxed: Option<TestId> = None;
        for (bit, kind) in [
            (crate::tir::boxed::STR, TypeTest::Str),
            (crate::tir::boxed::NUMBER, TypeTest::Number),
            (crate::tir::boxed::LONG, TypeTest::Long),
            (crate::tir::boxed::BOOL, TypeTest::Bool),
        ] {
            if kinds & bit != 0 {
                let k = self.prog.add_test(kind);
                boxed = Some(match boxed {
                    Some(b) => self.prog.add_test(TypeTest::Or(b, k)),
                    None => k,
                });
            }
        }
        let class = self.prog.add_test(test);
        TypeTest::Or(boxed.unwrap(), class)
    }

    pub fn test_for(&mut self, t: TypeId, sty: TypeId, span: Span, unchecked: bool) -> TestId {
        self.test_for_of(t, sty, span, unchecked, false)
    }

    /// `test_for`, `pattern` saying the type is a typed pattern's: there a wildcard asks nothing of the JVM's array
    /// test whatever its bounds, alone or under a union (scalac reads a pattern-bound symbol as a wildcard:
    /// TypeTestsCasts.scala 66-74 `replaceP`, applied at 180), where an `isInstanceOf`'s is asked by its bound. The
    /// test made and the words told are the written type's either way.
    fn test_for_of(&mut self, t: TypeId, sty: TypeId, span: Span, unchecked: bool, pattern: bool) -> TestId {
        let t = self.deref_alias(t);
        // An inline body's tests are checked where it expands, with the call's types, as scalac
        // checks them on the inlined code alone; a generator's pattern without `case` reports a
        // test it cannot check as refutable instead (`refutable_is_error`).
        let unchecked = unchecked || self.checks_inline_definition() || self.refutable_is_error;
        // Inside a quote a type parameter is filled in where the quote is instantiated, and in a
        // stored inline body where the body is instantiated, and the test is derived again there.
        if (self.quote.level > 0 || self.checks_inline_definition()) && matches!(self.types.get(t), Type::Param(_) | Type::AppParam(..)) {
            let test = self.prog.add_test(TypeTest::Always);
            self.prog.deferred_tests.insert(test, t);
            return test;
        }
        let test = match self.types.get(t) {
            // `Any` and `Matchable` erase to `Object` (`TypeErasure.normalizeClass`), whose test takes everything but
            // `null`: dotty folds it only for a match's scrutinee that conforms to `Object` (TypeTestsCasts.scala
            // 255-258, `conforming_test` here) and writes `isInstanceOf[Object]` otherwise (283, 358-359).
            Type::Any => TypeTest::AnyVal,
            Type::Error => TypeTest::Always,
            Type::Param(_) | Type::AppParam(..) => {
                if !unchecked {
                    let msg = format!(
                        "the type test for {} cannot be checked at runtime because it refers to a type parameter",
                        self.show(t)
                    );
                    self.warn_as(span, msg, crate::source::Warning::unchecked());
                }
                let hi = match self.types.get(t) {
                    Type::Param(p) => self.syms.tparam(p).upper,
                    // `F[Int]` under `F[X] <: Base` erases to its applied bound's erasure
                    // (TypeErasure.scala 773-779, `checkedSuperType`).
                    Type::AppParam(p, args) => self.app_param_upper(p, args).unwrap_or(ANY),
                    _ => ANY,
                };
                return self.bound_test(t, hi, sty, span);
            }
            Type::Union(a, b, _) => {
                let (x, y) = (self.test_for_of(a, sty, span, unchecked, pattern), self.test_for_of(b, sty, span, unchecked, pattern));
                TypeTest::Or(x, y)
            }
            Type::Inter(a, b) => {
                let (x, y) = (self.test_for_of(a, sty, span, unchecked, pattern), self.test_for_of(b, sty, span, unchecked, pattern));
                TypeTest::And(x, y)
            }
            // The refinement itself is not checked, as scalac tests the class alone.
            Type::Refined(parent, _) => return self.test_for(parent, sty, span, true),
            Type::Rec(body) => return self.test_for(body, sty, span, true),
            Type::Lit(l) => {
                let v = self.types.lit_val(l);
                TypeTest::Value(self.literal_expr(v))
            }
            // An enum's singleton case is its value's type: the test of the value
            // (TypeTestsCasts.scala 325-326), as `case _: x.type` makes it.
            Type::Class(c, _) if self.syms.class(c).singleton.is_some_and(|v| self.static_enum_value(v)) => {
                let v = self.syms.class(c).singleton.unwrap();
                let term = self.types.mk(Type::Term(v));
                let value = self.prog.add(TExpr::Static(v));
                self.prog.set_type(value, term);
                TypeTest::Value(value)
            }
            Type::Class(c, args) => {
                // The JVM's test of an array reads the element's class (`jvm::Gen::array_test_of`): it is told
                // uncheckable where the element is (`checkable_array_test`), by a type test and by a pattern
                // alike, alone or as a member of a union or an intersection. Elsewhere an array carries no
                // element, and its argument is asked as any class's.
                let undetermined = match self.jvm && c == self.b.array {
                    true => {
                        let asked = if pattern { pattern_wildcards(&self.types.clone(), t) } else { t };
                        !self.checkable_array_test(asked, sty)
                    }
                    false => args != EMPTY_LIST && !self.args_determined(c, args, sty),
                };
                if !unchecked && undetermined {
                    let msg = format!(
                        "the type test for {} cannot be checked at runtime because its type arguments can't be determined from {}",
                        self.show(t),
                        self.show(sty)
                    );
                    self.warn_as(span, msg, crate::source::Warning::unchecked());
                }
                let boxed = self.box_test(c);
                let primitive = self.primitive_test(c);
                let b = &self.b;
                if let Some(test) = primitive {
                    test
                } else if c == b.string {
                    TypeTest::Str
                } else if c == b.unit {
                    TypeTest::Unit
                } else if c == b.array {
                    TypeTest::Array
                } else if c == b.null {
                    TypeTest::Null
                } else if c == b.any_ref {
                    TypeTest::AnyRef
                } else if c == b.any_val {
                    TypeTest::AnyVal
                } else if self.is_function_class(c) {
                    TypeTest::Function((self.syms.class(c).tparams.len() - 1) as u8)
                } else if let Some(test) = boxed {
                    test
                } else if Some(c) == b.cons_tuple && b.non_empty_tuple.is_some() && !self.link_mode() {
                    // `h *: t` is any tuple of one element or more, as scalac tests it
                    // (`Tuples.isInstanceOfNonEmptyTuple`): the tuple classes extend `NonEmptyTuple`.
                    TypeTest::Trait(b.non_empty_tuple.unwrap())
                } else if self.is_tuple_class(c) && self.syms.class(c).tparams.len() > 22 && b.non_empty_tuple.is_some() {
                    // A tuple type past 22 elements, a TupleXXL's, is any tuple of one element or
                    // more to scalac's test (`Tuples.isInstanceOfNonEmptyTuple`), as `h *: t` is.
                    TypeTest::Trait(b.non_empty_tuple.unwrap())
                } else {
                    match (self.syms.class(c).kind, self.syms.class(c).js) {
                        // An opaque type erases to its underlying type everywhere, so its test
                        // is that type's; outside its scope the test is unchecked (Magnolia's
                        // `v.isInstanceOf[p]` on a default value of an opaque field).
                        (ClassKind::Opaque, _) => {
                            if !unchecked && !self.transparent.contains(&c) {
                                let msg = format!(
                                    "the type test for {} cannot be checked at runtime because it refers to an opaque type",
                                    self.show(t)
                                );
                                self.warn_as(span, msg, crate::source::Warning::unchecked());
                            }
                            match self.opaque_erasure(t) {
                                Some(u) => return self.test_for(u, sty, span, true),
                                None => TypeTest::Always,
                            }
                        }
                        // A JS trait leaves no trace on its instances, which are plain JS objects.
                        (ClassKind::Trait, JsKind::Native | JsKind::Object) => {
                            let msg = format!(
                                "{} is a JS trait, which cannot be tested at runtime; test a native class or a property instead",
                                self.name_str(self.syms.class(c).name)
                            );
                            self.error_by(crate::source::Group::Backend, span, msg);
                            TypeTest::Always
                        }
                        (ClassKind::Trait | ClassKind::Enum, _) => self.boxed_test(c, TypeTest::Trait(c)),
                        _ => self.boxed_test(c, TypeTest::Class(c)),
                    }
                }
            }
            // An abstract type member erases to its bound (cats' newtypes, `NonEmptySetImpl.Type[A]`
            // with `Type[A] <: AnyRef`), and the test is unchecked as a type parameter's is.
            Type::Member(..) | Type::AppMember(..) | Type::Decl(_) => {
                if !unchecked {
                    let msg = format!(
                        "the type test for {} cannot be checked at runtime because it refers to an abstract type member",
                        self.show(t)
                    );
                    self.warn_as(span, msg, crate::source::Warning::unchecked());
                }
                let (_, hi) = self.member_bounds(t);
                return self.bound_test(t, hi, sty, span);
            }
            // A class through its prefix is tested as the class; dotty's matcher adds a test of
            // the instance's outer (`PatternMatcher.addOuterTest`), which teq does not make.
            Type::Nested(_, class) => return self.test_for_of(class, sty, span, unchecked, pattern),
            // A singleton type's test is `isInstance` of the singleton (TypeTestsCasts.scala
            // 325-326), the identity test `case _: x.type` makes, the path's value read at the
            // test, an inline forwarder at its end left a member read (`applies_forwarder`); a
            // path the typer cannot name here (a member of no enclosing class) is the error
            // below.
            Type::Term(_) | Type::Select(..) => {
                match self.path_expr(t, span, false) {
                    Some(value) => {
                        self.prog.set_type(value, t);
                        TypeTest::Value(value)
                    }
                    None => {
                        let msg = format!("this type cannot be tested at runtime: {}", self.show(t));
                        self.error_by(crate::source::Group::Own, span, msg);
                        TypeTest::Always
                    }
                }
            }
            _ => {
                // The reference refuses two of these itself: a test for `Nothing` in its erasure
                // (`TypeTestsCasts`: the class cannot be used in runtime type tests), a type
                // lambda after its typer (a type parameter is missing); any other is teq's own.
                let group = match self.types.get(t) {
                    Type::Nothing => crate::source::Group::Erasure,
                    Type::Lambda(..) => crate::source::Group::PostTyper,
                    _ => crate::source::Group::Own,
                };
                let msg = format!("this type cannot be tested at runtime: {}", self.show(t));
                self.error_by(group, span, msg);
                TypeTest::Always
            }
        };
        self.prog.add_test(test)
    }

    /// The test of a primitive class's values (`Int` to `Boolean`): a `Char` is a string on
    /// JavaScript, tested as `String` is.
    pub(super) fn primitive_test(&self, c: ClassId) -> Option<TypeTest> {
        let b = &self.b;
        Some(if c == b.int {
            TypeTest::Int
        } else if c == b.double {
            TypeTest::Number
        } else if c == b.long {
            TypeTest::Long
        } else if c == b.byte {
            TypeTest::Byte
        } else if c == b.short {
            TypeTest::Short
        } else if c == b.float {
            TypeTest::Float
        } else if c == b.char {
            if self.jvm || self.interp {
                TypeTest::Char
            } else {
                TypeTest::Str
            }
        } else if c == b.boolean {
            TypeTest::Bool
        } else {
            return None;
        })
    }

    /// Whether the enum value `v` is read as a static (its companion an object of a package or
    /// of objects), the reference a program's `E.V` is.
    pub(super) fn static_enum_value(&self, v: SymId) -> bool {
        let Owner::Class(o) = self.syms.sym(v).owner else { return false };
        let info = self.syms.class(o);
        info.kind == ClassKind::Object && info.local_module.is_none() && info.inner_object.is_none() && self.is_static_owner(info.owner)
    }

    /// `test`, the class test of a pattern of type `t`, with the test of the instance's outer
    /// that dotty's `PatternMatcher.addOuterTest` adds (PatternMatcher.scala 840): for a class
    /// nested in a class through a singleton prefix (`a.I`, `O.this.I` for the bare `I`), that
    /// the instance's outer is the prefix's value; through a projection `P#I` whose class `I`'s
    /// owner does not derive from, that the outer is a `P`. A class whose outer owner is static,
    /// or a trait of abstract members alone (dotty's `PureInterface`, no outer accessor), has none.
    pub(super) fn outer_tested(&mut self, test: TestId, t: TypeId, span: Span) -> TestId {
        let t = self.deref_alias(t);
        let (c, pre) = match self.types.get(t) {
            Type::Nested(p, class) => match self.types.get(class) {
                Type::Class(c, _) => (c, p),
                _ => return test,
            },
            Type::Class(c, _) if self.is_inner_class(c) => match self.syms.class(c).owner {
                Owner::Class(o) => (c, self.types.mk(Type::This(o))),
                _ => return test,
            },
            _ => return test,
        };
        let Some(o) = self.enclosing_instance_class(c) else { return test };
        if self.syms.class(c).kind == ClassKind::Trait && self.pure_interface(c) {
            return test;
        }
        let inner = match self.types.get(pre) {
            // `O.this` of a class the match is not inside names no instance here.
            Type::This(k) if !self.env.frames.iter().any(|f| matches!(f, super::Frame::Class(x) if *x == k)) => return test,
            Type::This(_) | Type::Term(_) | Type::Select(..) => match self.prefix_value(pre) {
                Some(v) => self.prog.add_test(TypeTest::Value(v)),
                None => return test,
            },
            Type::Class(k, _) if self.is_module_class(k) => match self.prefix_value(pre) {
                Some(v) => self.prog.add_test(TypeTest::Value(v)),
                None => return test,
            },
            Type::Class(k, _) if !self.derives_from(o, k) => self.test_for(pre, ANY, span, true),
            _ => return test,
        };
        let accessor = self.outer_accessor(c);
        let outer = self.prog.add_test(TypeTest::Outer(accessor, inner));
        self.prog.add_test(TypeTest::And(test, outer))
    }

    /// Whether the scrutinee type `sty` names the enclosing instance an inner class's pattern
    /// type `t` is tested against: `t`'s prefix (`o` of `o.A`, `O.this` of a bare `A` inside `O`)
    /// is the one `sty` names its owner's instance through (`o.T`, a bare `T` inside `O`), so
    /// that the children of `sty` are the class through that prefix (`TypeOps.childPrefix`).
    pub(super) fn prefix_agrees(&mut self, t: TypeId, sty: TypeId) -> bool {
        let t = self.deref_alias(t);
        let (c, pre) = match self.types.get(t) {
            Type::Nested(p, class) => match self.types.get(class) {
                Type::Class(c, _) => (c, p),
                _ => return false,
            },
            Type::Class(c, _) => match self.syms.class(c).owner {
                Owner::Class(o) => (c, self.types.mk(Type::This(o))),
                _ => return false,
            },
            _ => return false,
        };
        let Owner::Class(o) = self.syms.class(c).owner else { return false };
        let sty = self.deref(sty);
        let sty = if self.types.is_path(sty) { self.widen_path(sty) } else { sty };
        let stated = match self.scrutinee_prefix(c, sty) {
            Some(p) => p,
            None => match self.types.get(sty) {
                Type::Class(k, _) if self.syms.class(k).owner == Owner::Class(o) => self.types.mk(Type::This(o)),
                _ => return false,
            },
        };
        self.same_type(stated, pre)
    }

    /// dotty's `PureInterface` trait (`TreeInfo.defKind`, `TreeUnpickler.indexStats` for a
    /// loaded one): its members are deferred methods and values and types alone, no class and
    /// no default argument.
    pub(super) fn pure_interface(&mut self, c: ClassId) -> bool {
        if !self.syms.class(c).nested.is_empty() {
            return false;
        }
        let members = self.syms.class(c).member_order.clone();
        members.into_iter().all(|m| {
            let info = self.syms.sym(m);
            let kind = info.kind;
            matches!(kind, SymKind::Def | SymKind::Val | SymKind::Var)
                && info.mods & mods::LAZY == 0
                && self.is_abstract_member(m)
                && (kind != SymKind::Def || !self.has_default_parameter(m))
        })
    }

    /// Whether a parameter of the method `m` has a default argument. A method the program
    /// defines is asked in its definition's clauses, as `is_abstract_member` asks its body:
    /// dotty reads the untyped tree (`TreeInfo.defKind`: `vparams.forall(_.rhs.isEmpty)`) where
    /// `Namer` gives the class its flags (`setNoInitsFlags(parentsKind(parents), bodyKind(rest))`),
    /// which `ExplicitOuter.needsOuterIfReferenced` reads, and no member's type is asked. Its
    /// signature would name types whose owners may be in progress: a val in whose initialiser
    /// the question stands, or one another worker is completing while this one holds the
    /// loader's lock. A var's setter, which the namer made without a definition, is the def
    /// dotty's `Desugar.valDef` writes for it, of one parameter without a right side, and its
    /// signature is the var's. A member without a definition otherwise (an outer accessor, a
    /// library's) is asked in its signature.
    fn has_default_parameter(&mut self, m: SymId) -> bool {
        let written = {
            let info = self.syms.sym(m);
            if !self.program_file(info.file) {
                None
            } else if info.def.is_none() {
                (info.mods & mods::SETTER != 0).then_some(false)
            } else {
                match info.def.and_then(|d| self.ast(info.file).defs.get(d.idx())).map(|def| &def.kind) {
                    Some(DefKind::Fun(f)) => Some(f.clauses.iter().any(|cl| cl.params.iter().any(|p| p.default.is_some()))),
                    _ => None,
                }
            }
        };
        written.unwrap_or_else(|| self.sig_of(m).clauses.iter().any(|cl| cl.params.iter().any(|p| p.has_default)))
    }

    /// Whether the scrutinee type fixes the type arguments a test asks for: `Some[Int]` on an
    /// `Option[Int]`, but not `List[Int]` on `Any`, whose elements the run time cannot see.
    fn args_determined(&mut self, c: ClassId, args: TList, sty: TypeId) -> bool {
        let asked = self.types.items(args).to_vec();
        let tested = self.applied_class(c, &asked);
        let mark = self.snapshot();
        let below = self.is_sub(sty, tested);
        self.rollback(&mark);
        if below {
            return true;
        }
        self.settle_class(c);
        let n = self.syms.class(c).tparams.len();
        let (known, _) = self.solve_pattern_class(c, n, sty);
        asked.iter().zip(&known).all(|(&a, &k)| {
            let a = self.deref_canonical(a);
            matches!(a, ANY | NOTHING | ERROR) || self.types.is_wild(a) || self.deref_canonical(k) == a || self.is_case_binder(a)
        })
    }

    /// Whether the JVM's test against the array type `t` is as much as the type says, for a value of type `sty`:
    /// scalac's `whyUncheckable` for an array (TypeTestsCasts.scala 142-146, its `recur`): the element asked against the
    /// scrutinee's element, against `Any` where the scrutinee is no array. Not an array: no.
    fn checkable_array_test(&mut self, t: TypeId, sty: TypeId) -> bool {
        // An opaque type that stands for itself is asked nothing (`names_cyclic_opaque`).
        if self.names_cyclic_opaque(t, &mut Vec::new()) || self.names_cyclic_opaque(sty, &mut Vec::new()) {
            return false;
        }
        match self.aliased_array_element(t) {
            Some(elem) => {
                // What the value is already, the test need not see: `X <:< P`, the first thing `recur` asks
                // (TypeTestsCasts.scala 136), of the value's whole type: a type parameter bounded by the array, an
                // intersection with it.
                let mark = self.snapshot();
                let below = self.is_sub(sty, t);
                self.rollback(&mark);
                if below {
                    return true;
                }
                let from = self.scrutinee_element(sty);
                self.checkable_array_element(elem, from)
            }
            None => false,
        }
    }

    /// Whether `t` names an opaque type that stands for itself where its scope is open (`opaque type Self = Self |
    /// Null`, `opaque type Chain = Array[Chain]`, `opaque type Fix[F[_]] = F[Fix[F]]`): scalac refuses the
    /// definition (E140), the tree does not yet, and neither its subtype check nor the element's reading ends on
    /// one. `open`: the opaque types whose definitions are being read, each as it is defined (its parameters
    /// unfilled: an argument that names the type again, `W[W[Int]]`, is no cycle).
    fn names_cyclic_opaque(&mut self, t: TypeId, open: &mut Vec<ClassId>) -> bool {
        if let Type::Class(c, _) = self.types.get(t) {
            if self.syms.class(c).kind == ClassKind::Opaque && self.transparent.contains(&c) {
                if open.contains(&c) {
                    return true;
                }
                self.complete_class(c);
                if let Some(under) = self.syms.class(c).underlying {
                    open.push(c);
                    let cyclic = self.names_cyclic_opaque(under, open);
                    open.pop();
                    if cyclic {
                        return true;
                    }
                }
            }
        }
        let mut parts = Vec::new();
        self.types.parts(t, &mut parts);
        parts.into_iter().any(|p| self.names_cyclic_opaque(p, open))
    }

    /// What a value of the type `sty` holds where it is an array, as far as the type says: its element, a
    /// wildcard's upper bound (`Array[? <: G[String]]` holds `G[String]`s); `Any` for a type that names no array.
    fn scrutinee_element(&mut self, sty: TypeId) -> TypeId {
        match self.aliased_array_element(sty) {
            Some(e) => match self.types.get(e) {
                Type::Wild => ANY,
                Type::BoundedWild(_, hi) => hi,
                _ => e,
            },
            None => ANY,
        }
    }

    /// The element of the array type `t`, its aliases read through (`Worker::array_element` reads a variable's
    /// instance alone).
    fn aliased_array_element(&mut self, t: TypeId) -> Option<TypeId> {
        let t = self.deref_alias(t);
        match self.types.get(t) {
            Type::Class(c, args) if c == self.b.array => self.types.items(args).first().copied(),
            _ => None,
        }
    }

    /// Whether the JVM's test of an array sees what the element type `elem` says, the scrutinee's element being
    /// `from`: an array carries its component's class, so a class is seen; an applied class where its arguments
    /// are determined (`element_args_determinable`); an array of such, against the element of `from`; a type
    /// parameter and an abstract type are not.
    fn checkable_array_element(&mut self, elem: TypeId, from: TypeId) -> bool {
        // A type variable the case binds asks nothing, as a wildcard (a pattern-bound symbol: `replaceP`,
        // TypeTestsCasts.scala 66-74), at the element as among a class's arguments (`element_args_determinable`).
        if self.is_case_binder(elem) || {
            let bound = self.deref_canonical(elem);
            self.is_case_binder(bound)
        } {
            return true;
        }
        let elem = self.deref_alias(elem);
        // A bounded wildcard is as its bound is: nothing to see where the scrutinee's element is within it; else
        // the test sees a class's bound, and not a type parameter's or an abstract type's (TypeTestsCasts.scala
        // 64 and 140-141: `isAbstract`; scalac asks it of the bound's symbol as written, an alias's too, and so
        // warns of `? <: AnyRef`: not followed, tests/errors/array_test_wildcard_alias.scala). A typed pattern's
        // wildcard asks nothing at all: the array leaf reads its type with plain wildcards (`test_for_of`).
        if let Type::BoundedWild(_, hi) = self.types.get(elem) {
            let mark = self.snapshot();
            let within = self.is_sub(from, hi);
            self.rollback(&mark);
            let hi = self.deref_alias(hi);
            return within || !matches!(self.types.get(hi), Type::Param(_) | Type::AppParam(..) | Type::Member(..) | Type::AppMember(..) | Type::Decl(_));
        }
        // What the scrutinee's element is already, the test need not see (`X <:< P`, TypeTestsCasts.scala 136).
        let mark = self.snapshot();
        let conforms = self.is_sub(from, elem);
        self.rollback(&mark);
        if conforms {
            return true;
        }
        // A value's element that is a type parameter (a wildcard the receiver's type captured among them) is known by
        // its bound from here on (`foundClasses`' `effectiveClass`, the constraint of `typeArgsDeterminable`).
        let from = {
            let mut from = self.deref_alias(from);
            let mut seen: Vec<TParamId> = Vec::new();
            while let Type::Param(p) = self.types.get(from) {
                // A parameter met again bounds itself through another: nothing more is known of it.
                if seen.contains(&p) {
                    break;
                }
                seen.push(p);
                let upper = self.syms.tparam(p).upper;
                from = self.deref_alias(upper);
            }
            from
        };
        // An opaque type: outside its scope an abstract type, which the test does not see (told as a plain opaque
        // type's test is, `test_for`; scalac's `isAbstract`, TypeTestsCasts.scala 64 and 140-141); inside it, what
        // it stands for.
        if let Type::Class(c, _) = self.types.get(elem) {
            if self.syms.class(c).kind == ClassKind::Opaque {
                return match self.opaque_underlying(elem) {
                    Some(under) => self.checkable_array_element(under, from),
                    None => false,
                };
            }
        }
        match self.types.get(elem) {
            Type::Class(c, args) if c == self.b.array => {
                let inner = self.scrutinee_element(from);
                let element = self.types.items(args).first().copied();
                element.map_or(true, |e| self.checkable_array_element(e, inner))
            }
            // A class defined in a block is told uncheckable where a class of the value's own element cannot see it
            // (TypeTestsCasts.scala 174-176: `P.classSymbol.isLocal`, `foundClasses(X)`, `isInaccessibleChildOf`).
            Type::Class(c, args) if args == EMPTY_LIST => !(self.defined_in_block(c) && self.has_class_outside_blocks(from)),
            Type::Class(c, args) => {
                // Each member of a scrutinee's union by its own (TypeTestsCasts.scala 148-155).
                let from = self.deref_alias(from);
                match self.types.get(from) {
                    Type::Union(x, y, _) => self.checkable_array_element(elem, x) && self.checkable_array_element(elem, y),
                    _ => self.element_args_determinable(c, args, from),
                }
            }
            Type::Union(a, b, _) | Type::Inter(a, b) => self.checkable_array_element(a, from) && self.checkable_array_element(b, from),
            // A singleton's test looks at the class the path's value has.
            Type::Any | Type::Nothing | Type::Lit(_) | Type::Wild | Type::Term(_) | Type::Select(..) | Type::This(_) => true,
            _ => false,
        }
    }

    /// Whether `c` is defined in a block, or inside a class that is (dotty's `Symbol.isLocal`).
    fn defined_in_block(&self, mut c: ClassId) -> bool {
        loop {
            match self.syms.class(c).owner {
                Owner::Local => return true,
                Owner::Package(_) => return false,
                Owner::Class(o) => c = o,
            }
        }
    }

    /// Whether a class of the type `from` (`foundClasses(X)`, TypeTestsCasts.scala 402-407: each part of a union or
    /// an intersection) is defined outside every block, from where a class defined in one cannot be seen
    /// (`isInaccessibleChildOf`, SymUtils.scala 338-346: the term nearest around the value's class is not around
    /// the local class). A value's class of a block is taken as the same block's: teq's owner does not say which.
    fn has_class_outside_blocks(&mut self, from: TypeId) -> bool {
        let from = self.deref_alias(from);
        match self.types.get(from) {
            Type::Any => true,
            Type::Class(k, _) => !self.defined_in_block(k),
            Type::Union(a, b, _) | Type::Inter(a, b) => self.has_class_outside_blocks(a) || self.has_class_outside_blocks(b),
            _ => false,
        }
    }

    /// scalac's `typeArgsDeterminable` (TypeTestsCasts.scala 76-133) for an array's element `c[args]` against the
    /// scrutinee's element `from`: `c`'s parameters, constrained by `c[..] <: from` and then maximised, give a
    /// type that conforms to the element asked. Parameter by parameter: a wildcard asks nothing; a covariant one is
    /// maximised to its upper bound (what `from` gives, else the declared one), which has to conform to the
    /// argument (`Co[Any]`, not `Co[String]` from `Any`); a contravariant one to its lower bound, which the
    /// argument has to conform to (`Contra[Nothing]`); an invariant one is only what `from` fixes (`G[String]` of an
    /// `Array[G[String]]`): `G[Any]` is no `G[?]`.
    fn element_args_determinable(&mut self, c: ClassId, args: TList, from: TypeId) -> bool {
        self.settle_class(c);
        let tparams = self.syms.class(c).tparams.clone();
        let asked = self.types.items(args).to_vec();
        if asked.len() != tparams.len() {
            return false;
        }
        let first_var = self.tvars.len();
        let mark = self.snapshot();
        let vars: Vec<TypeId> = tparams.iter().map(|_| self.fresh_var()).collect();
        let applied = self.applied_class(c, &vars);
        // Constrained where the class can be the scrutinee's element at all; unrelated, nothing is known.
        let inner = self.snapshot();
        if !self.is_sub(applied, from) {
            self.rollback(&inner);
        }
        let mut determined = true;
        for (i, &p) in tparams.iter().enumerate() {
            let a = self.deref_canonical(asked[i]);
            // A wildcard asks nothing; a bounded one asks what its bounds say of the maximised parameter (`P1 <:< P`).
            let bounds = match self.types.get(a) {
                Type::BoundedWild(lo, hi) if !(self.canon(lo) == NOTHING && self.canon(hi) == ANY) => Some((lo, hi)),
                _ => None,
            };
            if (self.types.is_wild(a) && bounds.is_none()) || a == ERROR || self.is_case_binder(a) {
                continue;
            }
            let (inst, lower, upper) = match self.types.get(vars[i]) {
                Type::Var(v) => {
                    let info = &self.tvars[v];
                    (info.inst, info.lower.clone(), info.upper.clone())
                }
                _ => (None, Vec::new(), Vec::new()),
            };
            let (declared_lower, declared_upper, variance) = {
                let info = self.syms.tparam(p);
                (info.lower, info.upper, info.variance)
            };
            let one = |w: &mut Self, bounds: &[TypeId]| match bounds {
                [b] => Some(w.zonk(*b)),
                _ => None,
            };
            let fixed = inst.map(|t| self.zonk(t));
            let ok = match variance {
                v if v > 0 => {
                    let max = fixed.or_else(|| one(self, &upper)).unwrap_or(declared_upper);
                    upper.len() <= 1 && self.is_sub(max, bounds.map_or(a, |(_, hi)| hi))
                }
                v if v < 0 => {
                    let max = fixed.or_else(|| one(self, &lower)).unwrap_or(declared_lower);
                    lower.len() <= 1 && self.is_sub(bounds.map_or(a, |(lo, _)| lo), max)
                }
                _ => {
                    // One type under two spellings (an alias) is one: each conforms to the other.
                    let exact = fixed.or_else(|| match (one(self, &lower), one(self, &upper)) {
                        (Some(lo), Some(hi)) if self.types.same(lo, hi) || (self.is_sub(lo, hi) && self.is_sub(hi, lo)) => Some(lo),
                        _ => None,
                    });
                    exact.is_some_and(|m| match bounds {
                        Some((lo, hi)) => self.is_sub(lo, m) && self.is_sub(m, hi),
                        None => self.types.same(m, a) || (self.is_sub(m, a) && self.is_sub(a, m)),
                    })
                }
            };
            if !ok {
                determined = false;
                break;
            }
        }
        self.rollback(&mark);
        // The question's own variables are no one's to solve later: each is closed, as a pattern class's are
        // (`solve_pattern_class_bounded`).
        for v in first_var..self.tvars.len() {
            if self.tvars[v].inst.is_none() {
                self.tvars[v].inst = Some(ANY);
            }
        }
        determined
    }

    /// A type variable the pattern of the case binds (`case l: List[t]`), which a type test
    /// leaves undetermined as it does a wildcard.
    fn is_case_binder(&self, t: TypeId) -> bool {
        self.cmp.case_binders.iter().any(|&(_, b)| b == t)
    }
}

/// `Array[C[?, ? <: B]]` as written: the element's type arguments are wildcards, which the
/// class of an array's component says nothing about, so the test is checkable.
fn array_element_args_wild(ast: &crate::ast::Ast, ty: crate::ast::TyExprId) -> bool {
    use crate::ast::TyExpr;
    let TyExpr::Apply(_, args) = ast.ty(ty) else { return false };
    let [elem] = ast.ty_list(args) else { return false };
    let TyExpr::Apply(_, elem_args) = ast.ty(*elem) else { return false };
    let wild = |t: crate::ast::TyExprId| matches!(ast.ty(t), TyExpr::Wildcard | TyExpr::BoundedWildcard(..));
    !ast.ty_list(elem_args).is_empty() && ast.ty_list(elem_args).iter().all(|&a| wild(a))
}

/// `t` with each bounded wildcard a plain one, at any depth.
fn pattern_wildcards(types: &TypeStore, t: TypeId) -> TypeId {
    match types.get(t) {
        Type::BoundedWild(..) => WILD,
        _ => types.map_parts(t, &mut |part| pattern_wildcards(types, part)),
    }
}

/// `T @unchecked`, or a type with such an argument (`List[T @unchecked]`), which is not warned
/// about as a type test that cannot be checked.
pub(super) fn type_unchecked(ast: &crate::ast::Ast, ty: crate::ast::TyExprId) -> bool {
    use crate::ast::TyExpr;
    match ast.ty(ty) {
        TyExpr::Unchecked(_) => true,
        TyExpr::Apply(_, args) => ast.ty_list(args).iter().any(|&a| type_unchecked(ast, a)),
        // Another annotation over it (`List[Int] @unchecked @Mark`), which the map goes through as
        // `TypeTestsCasts`' `replaceP` does (a `TypeMap` over the `AnnotatedType`).
        TyExpr::Annotated(inner, _) => type_unchecked(ast, inner),
        _ => false,
    }
}

