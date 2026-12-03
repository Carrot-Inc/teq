use super::apply::{ArgList, ArgSrc, ForBinder, ForRest};
use super::site::SiteOwner;
use super::{Frame, Worker};
use crate::ast::{self, mods, DefKind, Enumerator, Expr, ExprId, ListRef, Pat, Stmt, TyExpr, TyExprId};
use crate::intern::{FxMap, Name};
use crate::names;
use crate::source::{FileId, Span};
use crate::symbols::*;
use crate::tir::*;
use crate::tir::capture::{Form, Wrap};
use crate::types::*;
use std::sync::Arc;

/// What a lambda's body is to the partial function it is expected to be (`partial_body`).
#[derive(Clone, Copy, PartialEq)]
enum PartialBody {
    Match,
    /// The match that ends a block of statements, and the block (the match itself for a
    /// lambda of a tuple's elements, whose block is its bindings).
    BlockMatch(ExprId, ExprId),
    Other,
}

/// What a block's definitions are, for whether the value of the match that ends it names one
/// (`Worker::result_leaks`): the lambda at `outer`, the match at `inner`, the lambda's own
/// parameters `own` (the closure's, not the block's).
struct BlockLocals {
    outer: Span,
    inner: Span,
    own: Vec<SymId>,
}

/// A parameter of the callee a lambda's body applies to the lambda's parameters
/// (`Worker::callee_formal`): its type, a repeated one's as the sequence, and whether the callee
/// takes it by name.
#[derive(Clone, Copy)]
struct CalleeFormal {
    ty: TypeId,
    by_name: bool,
    /// The lambda's parameter is spread into the callee's repeated parameter (`xs*`).
    spread: bool,
}

/// The template a body withheld from its products is typed as.
pub const WITHHELD_TEMPLATE: &str = "$withheld";

/// An operand of a join (`Worker::annotated_join_type`): its type as dotty assigns it (`ty`, annotated
/// where it is), the type under the annotation (`under`), and whether that is a singleton (a stable
/// path's, a skolem's), as `TypeComparer.lub` reads `isSingleton`.
#[derive(Clone, Copy)]
struct Operand {
    ty: TypeId,
    under: TypeId,
    singleton: bool,
}

impl<'a> Worker<'a> {
    pub fn push_scope(&mut self) {
        self.env.frames.push(Frame::locals(self.sites.owners.len() as u32));
    }

    pub fn pop_scope(&mut self) {
        self.env.frames.pop();
    }

    pub fn bind_local(&mut self, name: Name, sym: SymId) {
        if let Some(Frame::Locals { names, .. }) = self.env.frames.last_mut() {
            names.push((name, sym));
        }
    }

    pub fn bind_given(&mut self, sym: SymId) {
        if let Some(Frame::Locals { givens, .. }) = self.env.frames.last_mut() {
            givens.push(sym);
        }
    }

    fn bind_local_class(&mut self, name: Name, c: ClassId) {
        if let Some(Frame::Locals { classes, .. }) = self.env.frames.last_mut() {
            classes.push((name, c));
        }
    }

    fn local_class_named(&self, name: Name) -> Option<ClassId> {
        match self.env.frames.last() {
            Some(Frame::Locals { classes, .. }) => classes.iter().rev().find(|(n, _)| *n == name).map(|&(_, c)| c),
            _ => None,
        }
    }

    pub(super) fn local_object_named(&self, name: Name) -> Option<ClassId> {
        let Some(Frame::Locals { names, .. }) = self.env.frames.last() else { return None };
        let s = names.iter().rev().find(|(n, _)| *n == name).map(|&(_, s)| s)?;
        let info = self.syms.sym(s);
        match self.types.get(info.sig.as_ref()?.ret) {
            Type::Class(c, _) if self.syms.class(c).local_module == Some(s) => Some(c),
            _ => None,
        }
    }

    /// A local class and a local object of one name in one block are companions, as at the
    /// top level.
    fn link_local_companion(&mut self, c: ClassId, name: Name) {
        let other = match self.syms.class(c).local_module {
            Some(_) => self.local_class_named(name),
            None => self.local_object_named(name),
        };
        if let Some(o) = other {
            self.syms.class_mut(c).companion = Some(o);
            self.syms.class_mut(o).companion = Some(c);
        }
    }

    /// A local object: an ordinary final class lifted with what it captures, and a lazy val
    /// holding its instance, which is made once per run of the block, as under scalac.
    fn enter_local_object(&mut self, file: FileId, d: ast::DefId) {
        let ast = self.cur_ast();
        let def = ast.def(d);
        let DefKind::Class(cls) = &def.kind else { return };
        let c = self.syms.new_class(def.name, ClassKind::Class, def.mods | mods::FINAL, Owner::Local, file, Some(d), def.span);
        self.def_classes.insert(file.0 as usize, d, c);
        // The companion `Desugar.classDef` makes for a case class of the block.
        if ast.synthetic_companions.binary_search(&d).is_ok() {
            self.syms.class_mut(c).synthetic_companion = true;
        }
        self.syms.class_mut(c).has_exports = !cls.exports.is_empty();
        self.record_self_alias(c);
        self.enter_class_annots(file, def, c);
        self.enter_body(file, c, &cls.body);
        let ty = self.types.class(c, &[]);
        let sym = self.new_local(def.name, SymKind::Val, ty, def.span);
        self.syms.sym_mut(sym).mods |= mods::LAZY;
        self.syms.class_mut(c).local_module = Some(sym);
        self.set_anon_env(c, Arc::new(self.env.clone()));
        self.bind_local(def.name, sym);
        if def.mods & mods::IMPLICIT != 0 {
            self.bind_given(sym);
        }
        self.link_local_companion(c, def.name);
    }

    /// A local structural given without parameters: dotty's local module (`Parsers.givenDef`,
    /// 4610-4623: `ModuleDef(name, templ)` where the given has no parameters), a local object
    /// whose class extends the given's type and holds its body, its lazy val a given of the block.
    fn enter_local_given_object(&mut self, file: FileId, d: ast::DefId) {
        let ast = self.cur_ast();
        let def = ast.def(d);
        let DefKind::Given(g) = &def.kind else { return };
        let c = self.syms.new_class(def.name, ClassKind::Class, mods::FINAL, Owner::Local, file, Some(d), def.span);
        self.def_classes.insert(file.0 as usize, d, c);
        self.syms.class_mut(c).has_exports = !g.exports.is_empty();
        self.record_self_alias(c);
        self.enter_body(file, c, &g.body);
        let ty = self.types.class(c, &[]);
        let sym = self.new_local(def.name, SymKind::Val, ty, def.span);
        self.syms.sym_mut(sym).mods |= mods::LAZY | mods::GIVEN | (def.mods & mods::ANONYMOUS);
        self.def_syms.insert(file.0 as usize, d, sym);
        self.syms.class_mut(c).local_module = Some(sym);
        self.set_anon_env(c, Arc::new(self.env.clone()));
        self.bind_local(def.name, sym);
        self.bind_given(sym);
    }

    /// A local structural given with parameters: dotty's local class beside a given def that makes
    /// one (`Parsers.givenDef`, 4610-4623: a `TypeDef` where the given has parameters), the
    /// class taking the given's type parameters and using clauses, the given found by the search
    /// and instantiated as the class (`TExpr::New`).
    fn enter_local_given_class(&mut self, file: FileId, d: ast::DefId) {
        let ast = self.cur_ast();
        let def = ast.def(d);
        let DefKind::Given(g) = &def.kind else { return };
        let c = self.syms.new_class(def.name, ClassKind::Class, mods::FINAL, Owner::Local, file, Some(d), def.span);
        self.def_classes.insert(file.0 as usize, d, c);
        self.syms.class_mut(c).has_exports = !g.exports.is_empty();
        self.record_self_alias(c);
        self.enter_ctor_params(file, c, &g.clauses);
        self.enter_body(file, c, &g.body);
        let sym = self.syms.new_sym(def.name, SymKind::Given, mods::GIVEN | (def.mods & mods::ANONYMOUS), Owner::Local, file, Some(d), def.span);
        self.syms.sym_mut(sym).impl_class = Some(c);
        if self.index.is_some() {
            self.index_local(sym);
        }
        self.def_syms.insert(file.0 as usize, d, sym);
        self.set_anon_env(c, Arc::new(self.env.clone()));
        self.bind_local(def.name, sym);
        self.bind_given(sym);
    }

    /// A local enum: a local class, and a local object for its companion, the block's object of
    /// the name merged with the members the enum makes (its values, its class cases and their
    /// lookups) or one made for them, whose instance each run of the block makes on its first
    /// use (`typer::namer::new_local_module`).
    fn enter_local_enum(&mut self, file: FileId, d: ast::DefId) {
        let name = self.cur_ast().def(d).name;
        self.enter_def(file, Owner::Local, d);
        let Some(&c) = self.def_classes.get(file.0 as usize, &d) else { return };
        let env = Arc::new(self.env.clone());
        self.set_anon_env(c, env.clone());
        self.bind_local_class(name, c);
        if let Some(companion) = self.syms.class(c).companion {
            self.set_anon_env(companion, env);
            let synthesized = self.syms.class(companion).def.is_none();
            if let (true, Some(m)) = (synthesized, self.syms.class(companion).local_module) {
                self.bind_local(name, m);
            }
        }
    }

    /// scalac's restriction (`PrepareInlineable.makeInlineable`, E162) on the block `items` of an
    /// inline method's body under the definition check: no case class, no case object and no
    /// enum case with parameters in the body of a method that is a class's or a package's
    /// member, each reported at its name; a local inline method, which is called only where it
    /// is defined, has none. Whether one was reported.
    fn refuses_case_classes(&mut self, items: &[Stmt]) -> bool {
        let Some(m) = self.inline_under_check() else { return false };
        if self.syms.sym(m).owner == Owner::Local {
            return false;
        }
        let ast = self.cur_ast();
        let class_msg = "Case class definitions are not allowed in inline methods or quoted code. Use a normal class instead.";
        let object_msg = "Case object definitions are not allowed in inline methods or quoted code. Use a normal object instead.";
        let mut refused: Vec<(Span, &str)> = Vec::new();
        for s in items {
            let Stmt::Def(d) = s else { continue };
            let def = ast.def(*d);
            let DefKind::Class(cls) = &def.kind else { continue };
            match cls.kind {
                ast::ClassKind::Object if def.mods & mods::CASE != 0 => refused.push((def.span, object_msg)),
                ast::ClassKind::Class if def.mods & mods::CASE != 0 => refused.push((def.span, class_msg)),
                ast::ClassKind::Enum => {
                    for c in &cls.body {
                        let Stmt::Def(cd) = c else { continue };
                        let case = ast.def(*cd);
                        if let DefKind::Class(k) = &case.kind {
                            if k.kind == ast::ClassKind::EnumCase && !k.clauses.is_empty() {
                                refused.push((case.span, class_msg));
                            }
                        }
                    }
                }
                _ => {}
            }
        }
        for &(span, msg) in &refused {
            self.error(span, msg);
        }
        !refused.is_empty()
    }

    /// scalac's restriction: a case class in the body of an inline method would be defined anew
    /// at every expansion. The body is typed when it is expanded, so the definition is found
    /// through the site and reported once.
    fn check_case_class_in_inline(&mut self, span: Span) {
        let file = self.env.file;
        let site = self.inline.sites.iter().find(|s| s.body_file == file && s.body_span.start <= span.start && span.end <= s.body_span.end);
        let Some((def_file, def_span)) = site.map(|s| (s.body_file, s.body_span)) else { return };
        let msg = "Case class definitions are not allowed in inline methods or quoted code. Use a normal class instead.";
        // Reported at the inline body, as scalac reports it at the definition, once for all of
        // its expansions.
        if self.history(super::merge::HistoryQuery::Reported(def_file, def_span, msg.to_string()), "a case class in an inline body, reported once") {
            return;
        }
        self.told_once("a case class in an inline body");
        self.diags.error(def_file, def_span, msg);
    }

    /// The class of the local object that `e` reads, when it is one.
    pub fn local_module_class(&self, e: TExprId) -> Option<ClassId> {
        let TExpr::Local(s) = self.prog.expr(e) else { return None };
        self.local_module_of_sym(s)
    }

    /// The class of the local object whose instance the lazy val `s` holds, when it is one.
    pub fn local_module_of_sym(&self, s: SymId) -> Option<ClassId> {
        let info = self.syms.sym(s);
        if info.mods & mods::LAZY == 0 {
            return None;
        }
        match self.types.get(info.sig.as_ref()?.ret) {
            Type::Class(c, _) if self.syms.class(c).local_module == Some(s) => Some(c),
            _ => None,
        }
    }

    /// The class of the object nested in a class or trait whose instance the val `s` of the
    /// outer holds, when it is one: lazy, or eager for an enum's companion made in a class.
    pub fn inner_object_of_sym(&self, s: SymId) -> Option<ClassId> {
        let info = self.syms.sym(s);
        if info.kind != SymKind::Val || info.mods & mods::MUTABLE != 0 {
            return None;
        }
        match self.types.get(info.sig.as_ref()?.ret) {
            Type::Class(c, _) if self.syms.class(c).inner_object == Some(s) => Some(c),
            _ => None,
        }
    }

    /// The object nested in the class or trait `outer` under `name`, which a method of the name
    /// may stand beside (`def ci(args: Any*)` and `object ci` of case-insensitive's syntax).
    pub fn nested_object_of(&self, outer: ClassId, name: Name) -> Option<ClassId> {
        let s = *self.syms.class(outer).members.get(&name)?;
        match self.syms.alternatives(s) {
            Some(alts) => alts.iter().find_map(|&a| self.inner_object_of_sym(a)),
            None => self.inner_object_of_sym(s),
        }
    }

    /// `this` of a local object's class and the object itself are one type, as `File.type`
    /// is for a top-level object; and an object's type is the singleton of a stable val
    /// declared as that type (scala-library's `val Nil = immutable.Nil`, whose `Nil.type` is
    /// the object), since the val can hold nothing but the one instance. An object nested in a
    /// class has an instance per enclosing instance: its class is the singleton named without
    /// a prefix (`R.type` inside the class, `implicitly[foo.type]` of an implicit object), not
    /// one named through another path (`a.R.type` takes `a.R` alone).
    pub(super) fn local_object_sub(&mut self, a: TypeId, b: TypeId) -> Option<bool> {
        let (ta, tb) = (self.types.get(a), self.types.get(b));
        match (ta, tb) {
            (Type::This(c), Type::Term(s)) | (Type::Term(s), Type::This(c)) if self.syms.class(c).local_module == Some(s) => Some(true),
            (Type::Class(c, args), Type::Term(s)) if args == EMPTY_LIST && self.is_module_class(c) && self.val_of_object(s, c) => Some(true),
            (Type::Class(c, args), Type::Select(p, s))
                if args == EMPTY_LIST
                    && (self.syms.class(c).kind == ClassKind::Object || (self.is_module_class(c) && matches!(self.types.get(p), Type::This(_))))
                    && self.val_of_object(s, c) =>
            {
                Some(true)
            }
            _ => None,
        }
    }

    /// Whether `s` is a stable val declared as the type of the object `c`, its signature asked
    /// for (`declared_singleton`).
    fn val_of_object(&mut self, s: SymId, c: ClassId) -> bool {
        let info = self.syms.sym(s);
        if !matches!(info.kind, SymKind::Val | SymKind::Param) || info.by_name || info.mods & mods::MUTABLE != 0 {
            return false;
        }
        let ret = self.sig_of(s).ret;
        if let Type::Term(m) | Type::Select(_, m) = self.types.get(ret) {
            let object = self.syms.class(c);
            if object.inner_object.or(object.module_sym) == Some(m) {
                return true;
            }
        }
        let ret = self.dealias(ret);
        matches!(self.types.get(ret), Type::Class(k, a) if k == c && a == EMPTY_LIST)
    }

    /// The module class of `s` that encloses the code typed: inside its own class a module's name
    /// stands for that class's `this` (`tpd.ref`: `This(tp.symbol.moduleClass)`), as a local object,
    /// an object nested in a class and a given object (`Parsers.givenDef`'s `ModuleDef`) need, whose
    /// value is set only once the instance is made.
    #[inline]
    pub(super) fn enclosing_module_class(&self, s: SymId) -> Option<ClassId> {
        let info = self.syms.sym(s);
        match info.kind {
            SymKind::Given => self.enclosing_module_class_of(s),
            SymKind::Val if info.mods & mods::LAZY != 0 => self.enclosing_module_class_of(s),
            _ => None,
        }
    }

    fn enclosing_module_class_of(&self, s: SymId) -> Option<ClassId> {
        let info = self.syms.sym(s);
        // A given object (a lazy given of a class of its own) or a local or inner object's lazy
        // val; any other name, an object of a package or an object's among them, is no such read.
        let k = match info.kind {
            SymKind::Given => info.impl_class.filter(|_| info.sig.as_ref().map_or(false, |sig| sig.tparams.is_empty() && sig.clauses.is_empty()))?,
            SymKind::Val if info.mods & mods::LAZY != 0 => match self.types.get(info.sig.as_ref()?.ret) {
                Type::Class(c, _) if self.syms.class(c).local_module == Some(s) || self.syms.class(c).inner_object == Some(s) => c,
                _ => return None,
            },
            _ => return None,
        };
        self.env.frames.iter().any(|f| matches!(f, Frame::Class(c) if *c == k)).then_some(k)
    }

    /// The local class `c` of kind `kind` checked where its block defines it and settled once its
    /// block knows what it captures (`finish_local_class`), its body seeing the block as `env`; a
    /// local object's instance and a local enum's companion's added to `out`.
    fn define_local_class(&mut self, c: ClassId, kind: ast::ClassKind, env: Arc<super::Env>, first: usize, out: &mut Vec<TStmt>) {
        match kind {
            ast::ClassKind::Class => {
                self.check_class(c);
                self.finish_local_class(c, first);
            }
            // A local object is an instance of its lifted class, made once per run of
            // the block on its first use, as scalac's lazy val holds it.
            // A local enum's companion is checked with the enum (`finish_local_enum`).
            ast::ClassKind::Object if self.syms.class(c).companion.is_some_and(|e| self.syms.class(e).kind == ClassKind::Enum) => {}
            ast::ClassKind::Object => {
                self.check_class(c);
                self.finish_local_class(c, first);
                if let Some(sym) = self.syms.class(c).local_module {
                    let init = self.new_instance(c, ast::ListRef::EMPTY, Span::default());
                    out.push(TStmt::Val(sym, init));
                }
            }
            ast::ClassKind::Enum => {
                let companion = self.syms.class(c).companion;
                if let Some(m) = companion {
                    self.set_anon_env(m, env);
                }
                self.check_class(c);
                self.finish_local_class(c, first);
                if let Some(m) = companion {
                    self.finish_local_enum(c, m, out);
                }
            }
            ast::ClassKind::Trait => {
                self.check_class(c);
                if !self.deferred_classes.is_empty() {
                    self.finish_deferred_classes(0, false);
                }
            }
            _ => {}
        }
    }

    /// The local enum `e` checked and its captures known: its cases, which pass those to its
    /// constructor, and its companion `m`, the local object whose instance holds the values,
    /// made first in its body as dotty's `DesugarEnums.expandSimpleEnumCase` places them, its
    /// lazy val defined here (`LazyVals.transformLocalDef`).
    fn finish_local_enum(&mut self, e: ClassId, m: ClassId, out: &mut Vec<TStmt>) {
        let first = self.prog.exprs.len();
        let children = self.syms.class(e).children.clone();
        for &child in &children {
            // A stored body's enum keeps its cases with it, as its body's nested classes are.
            self.note_nested_stored_class(e, child);
            self.check_class(child);
        }
        // The companion, its values made first in it (`instance_enum_values`).
        self.check_class(m);
        self.finish_local_class(m, first);
        if let Some(sym) = self.syms.class(m).local_module {
            let init = self.new_instance(m, ast::ListRef::EMPTY, Span::default());
            out.push(TStmt::Val(sym, init));
        }
    }

    pub fn value_sig(&mut self, ty: TypeId) -> Arc<MethodSig> {
        self.value_sigs.entry(ty).or_insert_with(|| Arc::new(MethodSig::value(ty))).clone()
    }

    pub fn new_local(&mut self, name: Name, kind: SymKind, ty: TypeId, span: Span) -> SymId {
        let file = self.env.file;
        // A product's binder renamed apart is its own name's local (`ReaderTables::binder_sources`).
        let name = match &self.cur_ast().reader {
            Some(r) if !r.binder_sources.is_empty() => r.binder_sources.get(&name).copied().unwrap_or(name),
            _ => name,
        };
        let sym = self.syms.new_sym(name, kind, 0, Owner::Local, file, None, span);
        let sig = self.value_sig(ty);
        let mut s = self.syms.sym_mut(sym);
        s.sig = Some(sig);
        s.state().done_fresh();
        if self.index.is_some() {
            self.index_local(sym);
        }
        sym
    }

    /// A local method symbol with the given parameters (name and type) and result type, which a
    /// macro makes through `Symbol.newMethod`.
    pub fn new_local_method(&mut self, name: Name, params: &[(Name, TypeId)], ret: TypeId, span: Span) -> SymId {
        let file = self.env.file;
        let sym = self.syms.new_sym(name, SymKind::Def, 0, Owner::Local, file, None, span);
        let mut clause = ClauseSig::default();
        for &(pname, ty) in params {
            let p = self.syms.new_sym(pname, SymKind::Param, 0, Owner::Local, file, None, span);
            let psig = self.value_sig(ty);
            let mut info = self.syms.sym_mut(p);
            info.sig = Some(psig);
            info.state().done_fresh();
            clause.params.push(ParamSig { name: pname, ty, by_name: false, repeated: false, has_default: false, sym: p });
        }
        let sig = Arc::new(MethodSig { tparams: Vec::new(), clauses: vec![clause], ret, declared: crate::tir::NO_TYPE });
        let mut s = self.syms.sym_mut(sym);
        s.sig = Some(sig);
        s.state().done_fresh();
        sym
    }

    /// A compiler temporary, `<prefix>$<index>`. `$` is a letter of Scala's identifiers, so a
    /// program may name a definition alike: the JavaScript emitter names a local apart from what
    /// its scope reads (`src/emit/scope.rs`), and the other backends refer by symbol.
    pub fn fresh_local(&mut self, prefix: &'static str, ty: TypeId, span: Span) -> SymId {
        self.indexed_local(prefix, 0, ty, span)
    }

    pub fn indexed_local(&mut self, prefix: &'static str, index: u32, ty: TypeId, span: Span) -> SymId {
        let name = match self.temp_names.get(&(prefix, index)) {
            Some(&n) => n,
            None => {
                let n = self.interner.intern(&format!("{}${}", prefix, index));
                self.temp_names.insert((prefix, index), n);
                n
            }
        };
        self.new_local(name, SymKind::Val, ty, span)
    }

    /// dotty names the parameters of a context closure the typer makes `contextual$N`, numbered per
    /// compilation unit as it types them (`ContextFunctionParamName.fresh()`, Desugar.scala
    /// 2073–2081), which is the source's order, an enclosing closure before one it holds: the
    /// closures of each program file made since the expression `from` are renamed so, from the first
    /// number of their file, counting the holes and splices of its quotes, which take one each, as
    /// the TASTy writer numbers them (`contextual_number`, over the same `ContextualOrder`). A body
    /// read back from a product is then named as the source's typing names it, and copies of one
    /// closure (an inline expansion's) as it.
    pub(super) fn number_contextual_params(&mut self, from: usize) {
        let order = ContextualOrder::of(&self.prog, &self.syms, &self.interner, from);
        for i in from..self.prog.exprs.len() {
            let e = TExprId(i as u32);
            let TExpr::Lambda(params, _) = self.prog.expr(e) else { continue };
            let Some(&(file, start, depth)) = order.closures.get(&e) else { continue };
            let source = self.source(file);
            if source.is_std || self.in_jar(file) || self.is_body_file(file) {
                continue;
            }
            let Some(first) = order.number(file, start, depth) else { continue };
            let syms: Vec<SymId> = self.prog.sym_list(params).to_vec();
            for (k, s) in syms.into_iter().enumerate() {
                let name = self.interner.intern(&format!("contextual${}", first + k as u32));
                self.syms.sym_mut(s).name = name;
            }
        }
    }

    /// An expected type is only useful for checking when it is not a bare unsolved variable.
    pub fn concrete_expected(&mut self, expected: Option<TypeId>) -> Option<TypeId> {
        let t = self.deref(expected?);
        match self.types.get(t) {
            Type::Var(_) => None,
            _ => Some(t),
        }
    }

    pub fn str_kind(&mut self, ty: TypeId) -> StrKind {
        let t = self.dealias(ty);
        // A constant or a union of them is read widened, as dotty reads a String asked of it
        // (`Types.widenUnion`: `" to " | " until "` is a `String`, `4 | 5` an `Int`); the operand's
        // own type stays what the typer made it.
        let t = match self.types.get(t) {
            Type::Lit(_) | Type::Union(..) => {
                let w = self.widen_union(t);
                self.dealias(w)
            }
            _ => t,
        };
        let t = self.canon(t);
        if t == self.b.t_string || t == self.b.t_char {
            StrKind::Str
        } else if t == self.b.t_int || t == self.b.t_boolean || t == self.b.t_byte || t == self.b.t_short {
            StrKind::Plain
        } else if t == self.b.t_double || t == self.b.t_float {
            StrKind::Double
        } else if t == self.b.t_long {
            StrKind::Long
        } else {
            StrKind::Generic
        }
    }

    /// How a value of type `ty` becomes a string, unless it is one to the target.
    pub(super) fn str_conversion(&mut self, ty: TypeId) -> Option<StrKind> {
        match self.str_kind(ty) {
            // A Char is a String already in JavaScript, and a `char` on the JVM and in the interpreter.
            StrKind::Str if (self.jvm || self.interp) && self.dealias_canonical(ty) == self.b.t_char => Some(StrKind::Str),
            StrKind::Str => None,
            kind => Some(kind),
        }
    }

    /// An operand of a concatenation as the string the concatenation makes of it.
    pub fn to_str(&mut self, te: TExprId, ty: TypeId) -> TExprId {
        match self.str_conversion(ty) {
            Some(kind) => self.prog.rendering(te, kind),
            None => te,
        }
    }

    /// The program's `x.toString`: the conversion its type has, and on a string the call itself,
    /// which a `null` receiver throws on, as dotty's typed tree keeps it (`"z".toString()`) and
    /// `BCodeBodyBuilder.genApply` invokes it (the concatenation's rendering, `genStringConcat`,
    /// is another conversion). A backend may elide it on a string by construction
    /// (`Program::is_non_null_string`); a JavaScript Char, a string never `null`, has none.
    pub fn to_string_call(&mut self, te: TExprId, ty: TypeId) -> TExprId {
        match self.str_conversion(ty) {
            Some(kind) => self.prog.to_string_call(te, kind),
            None if self.dealias_canonical(ty) == self.b.t_char => te,
            None => self.prog.to_string_call(te, StrKind::Str),
        }
    }

    pub fn check_expr(&mut self, e: ExprId, expected: TypeId) -> TExprId {
        self.check_expr_own(e, expected).0
    }

    /// `check_expr`, with the adapted tree's type (`adapt_typed`'s): what `ConstantTree(Typed(expr, _))` reads of an
    /// ascription's operand, a constant converted by the adaptation included. An operand ascribed to `Unit` is
    /// dropped without the warning, the remedy the warning names (`withDiscardWarnable`'s `isAscribedToUnit`);
    /// one written in braces is a block, whose result is no ascribed operand and is told as any other.
    pub(super) fn check_expr_adapted(&mut self, e: ExprId, expected: TypeId) -> (TExprId, TypeId) {
        let (te, ty) = self.type_expr(e, Some(expected));
        let discards = self.canon(expected) == self.b.t_unit;
        if discards && self.cur_ast().is_braced(e) {
            self.warn_discarded(e, te, ty);
        }
        let span = self.cur_ast().expr_span(e);
        let adapted = self.adapt_typed(te, ty, expected, span);
        if discards {
            self.mark_removed_discard(e, te, adapted.0);
        }
        adapted
    }

    /// `check_expr`, with the type the expression had before it was adapted.
    pub fn check_expr_own(&mut self, e: ExprId, expected: TypeId) -> (TExprId, TypeId) {
        let (te, own, _) = self.check_expr_own_adapted(e, expected);
        (te, own)
    }

    /// `check_expr_own`, with the adapted tree's type too (`adapt_typed`'s): what `typedAheadExpr(rhs, pt).tpe` gives,
    /// after every adaptation the expected type caused (a numeric widening, a conversion, the discarding into `Unit`).
    pub fn check_expr_own_adapted(&mut self, e: ExprId, expected: TypeId) -> (TExprId, TypeId, TypeId) {
        let (te, ty) = self.type_expr(e, Some(expected));
        let discards = self.canon(expected) == self.b.t_unit;
        if discards {
            self.warn_discarded(e, te, ty);
        }
        let span = self.cur_ast().expr_span(e);
        let (adapted, adapted_ty) = self.adapt_typed(te, ty, expected, span);
        if discards {
            self.mark_removed_discard(e, te, adapted);
        }
        (adapted, ty, adapted_ty)
    }

    /// A lambda whose body, typed under the result type the expected type gave (`body_ty`, the
    /// body's own type), has a type that holds the error type, which the lambda's own type does
    /// not show (`Worker::erroneous_lambdas`).
    fn note_erroneous_lambda(&mut self, lambda: TExprId, body_ty: Option<TypeId>) {
        if body_ty.is_some_and(|t| self.types.contains_error(t)) {
            self.erroneous_lambdas.push(lambda);
        }
    }

    /// scalac's warning for a pure value that a `Unit` swallows: `def f(): Unit = 5` (`Typer.adaptToSubType`'s
    /// `checkStatementPurity`). A value of a context function type is applied before it is dropped
    /// (`adapt_typed`), and the application is no pure value: the value as it stands is not judged.
    pub fn warn_discarded(&mut self, e: ExprId, te: TExprId, ty: TypeId) {
        let ty = self.deref_canonical(ty);
        if ty == self.b.t_unit || ty == NOTHING || ty == ERROR {
            return;
        }
        if self.as_context_function(ty).is_some() && !self.closure_as_written(te) {
            return;
        }
        let result = self.result_expr(e);
        if self.refuse_method_value(result, te, ty) {
            return;
        }
        if !self.warnable_pure(result, te) {
            return;
        }
        // A value that conforms to `Unit` where it stands (an opaque alias of it inside its scope, a type
        // bounded by it) is not dropped: `adaptToSubType` is reached where `tree.tpe <:< pt` fails.
        if !self.types.has_vars(ty) {
            let mark = self.snapshot();
            let conforms = self.is_sub(ty, self.b.t_unit);
            self.rollback(&mark);
            if conforms {
                return;
            }
        }
        let span = self.discard_point(result);
        // The value's type widened (`ValueDiscarding`'s `tp.widen`): `Int` for a `5`.
        let widened = self.widen_path(ty);
        let widened = self.widen_lit(widened);
        let msg = format!("Discarded non-Unit value of type {}. Add `: Unit` to discard silently.", self.show(widened));
        self.warn_as(span, msg, crate::source::Warning::id(crate::warnings::id::VALUE_DISCARDING));
    }

    /// scalac's warning for a statement that computes a value and drops it: `1; 2`. A closure
    /// the typer made, a method's eta-expansion (`f`, `f _`, `g(1)` short of a list), is an error
    /// instead (dotty's `checkStatementPurity`, E178), where a written function literal or an
    /// ascription to a function type is warned of.
    /// One whose typing failed past `mark` is checked for neither, as dotty checks no erroneous
    /// tree (a parser's recovery leaves such statements).
    pub fn warn_pure_statement(&mut self, e: ExprId, te: TExprId, ty: TypeId, mark: (usize, u32)) {
        let ty = self.deref_canonical(ty);
        if ty == self.b.t_unit || ty == ERROR {
            return;
        }
        if self.as_context_function(ty).is_some() && !self.closure_as_written(te) {
            return;
        }
        let result = self.result_expr(e);
        if matches!(self.prog.expr(te), TExpr::Lambda(..)) && self.typer_eta(result, te).is_some() {
            if !self.pure_closure(te) || self.failed_since(mark) {
                return;
            }
            let span = self.cur_ast().expr_span(result);
            let msg = format!("missing argument list for value of type {}", self.show(ty));
            self.error(span, msg);
            return;
        }
        if !self.warnable_pure(e, te) || self.failed_since(mark) {
            return;
        }
        let span = self.statement_point(e);
        self.warn_as(span, "A pure expression does nothing in statement position", crate::source::Warning::id(crate::warnings::id::PURE_EXPRESSION_IN_STATEMENT_POSITION));
    }

    /// A function value the typer made of a method's name is no value to drop: the reference refuses it where
    /// `Unit` is wanted as it does in statement position (`Typer.adapt`'s check of a closure it synthesized:
    /// "missing argument list"); a function literal the program wrote is dropped and told. `written` is the
    /// expression's result as written, `te` its typed tree (the value at the end of its blocks), `ty` the
    /// value's type. Whether the value is such a closure, refused or not.
    fn refuse_method_value(&mut self, written: ExprId, te: TExprId, ty: TypeId) -> bool {
        let Some(value) = self.typer_eta(written, te) else {
            return false;
        };
        if self.pure_closure(value) {
            let span = self.cur_ast().expr_span(written);
            let msg = format!("missing argument list for value of type {}", self.show(ty));
            self.error(span, msg);
        }
        true
    }

    /// The same refusal, and the discard's warning, where a lambda's result or a branch was dropped against a
    /// variable that became `Unit` (`recover_to_instance`): `te` of type `ty`, written `written`, was adapted
    /// to `adapted_ty`.
    pub(super) fn refuse_method_value_dropped(&mut self, written: ExprId, te: TExprId, ty: TypeId, adapted_ty: TypeId) {
        let ty = self.deref_canonical(ty);
        if self.deref_canonical(adapted_ty) != self.b.t_unit || ty == self.b.t_unit || ty == NOTHING || ty == ERROR {
            return;
        }
        self.warn_discarded(written, te, ty);
    }

    /// The closure at `te`, the value at the end of its blocks, where it is the eta-expansion the typer made of
    /// the method's reference written at `written` itself (`closureDef(meth)` with the synthetic span, for an
    /// `original` that is no function): the node the typer noted where it expanded the name (`eta_expansions`),
    /// for this place. A closure that an inline call's expansion, a reduced application or a `summon` left
    /// here was made of no name written here, also where a method's name was expanded inside it: the
    /// reference holds the call at such a place and refuses nothing.
    fn typer_eta(&self, written: ExprId, te: TExprId) -> Option<TExprId> {
        let mut closure = te;
        while let TExpr::Block(_, res) = self.prog.expr(closure) {
            closure = res;
        }
        if !matches!(self.prog.expr(closure), TExpr::Lambda(..)) {
            return None;
        }
        // The reference as written: inside the parentheses around it and before a trailing ` _`, whose typing
        // is its operand's (`Migrations.typedAsFunction`); an `apply` selected of a method's name names the
        // closure made of that name.
        let ast = self.cur_ast();
        let mut places = Vec::with_capacity(2);
        let mut reference = written;
        loop {
            match ast.expr(reference) {
                Expr::Parens(inner) | Expr::AsFunction(inner) => reference = inner,
                Expr::Select(inner, name) if name == names::APPLY => {
                    places.push(ast.expr_span(reference));
                    reference = inner;
                }
                _ => {
                    places.push(ast.expr_span(reference));
                    break;
                }
            }
        }
        let file = self.env.file;
        let mut value = te;
        loop {
            if let Some(&(Some((made_in, made_of)), _)) = self.eta_expansions.get(&value) {
                if made_in == file && places.contains(&made_of) {
                    return Some(closure);
                }
            }
            match self.prog.expr(value) {
                TExpr::Block(_, res) => value = res,
                _ => return None,
            }
        }
    }

    /// The test the two warnings share (`Typer.checkStatementPurity`): the reference's `isPureExpr`, asked of the
    /// port of `TreeInfo.exprPurity` (`expr_purity_under`, a written cast an effect), a call still pending none
    /// (an `Apply` to the reference's typer), with `withDiscardWarnable`'s exemption of `this`
    /// (`isThisTypeResult`), and only of a value the source wrote (`told_as_written`).
    fn warnable_pure(&mut self, written: ExprId, te: TExprId) -> bool {
        if matches!(self.prog.expr(te), TExpr::This) || !self.told_as_written(written, te) {
            return false;
        }
        self.is_pure_expr(te)
    }

    /// Whether the typed `te` is the value the source wrote at `written`, node for node, which is what the
    /// reference judges: a literal, a name that reads what it names, a selection of a member from such a
    /// value, a tuple or a creation (by `new` or by the class's name) of such values, a function literal, an
    /// operation on names and literals. Where the source wrote anything else, the typed tree can be an
    /// expansion's or a reduction's result (an inline call's, `summon`'s, a tuple's element, a function
    /// literal applied), a forwarder's call under a name, an anonymous class's creation or a `copy`, of which
    /// the reference judges the call it kept: those are not told, as a qualifier or an argument either. Nor
    /// is an object or its member written as a selection (a selection's purity is its qualifier's too: an
    /// object that holds a value or another object has an initialiser, and a package is no pure path). What
    /// the class of an object or of a creation runs is the purity's question (`class_no_inits`), not this
    /// walk's.
    fn told_as_written(&mut self, written: ExprId, te: TExprId) -> bool {
        let ast = self.cur_ast();
        let typed = self.prog.expr(te);
        let literal = matches!(typed, TExpr::Int(_) | TExpr::Long(_) | TExpr::Double(_) | TExpr::Bool(_) | TExpr::Char(_) | TExpr::Str(_) | TExpr::Unit | TExpr::Null);
        match ast.expr(written) {
            // A closure under an ascription (a function literal, or the one the ascription made of a method's
            // name) is a value the reference keeps under its `Typed`.
            Expr::Typed(..) if matches!(typed, TExpr::Lambda(..)) => true,
            Expr::Parens(inner) | Expr::Typed(inner, _) => self.told_as_written(inner, te),
            Expr::IntLit(_) | Expr::Number(_) | Expr::LongLit(_) | Expr::DoubleLit(_) | Expr::DecimalLit(_) | Expr::FloatLit(_) | Expr::BoolLit(_) | Expr::CharLit(_) | Expr::StringLit(_) | Expr::UnitLit | Expr::NullLit => literal,
            Expr::This | Expr::QualThis(_) => matches!(typed, TExpr::This),
            // A pickle's reference to a local or a parameter, by its symbol.
            Expr::SymRef(s) => matches!(typed, TExpr::Local(l) if l == s),
            Expr::Ident(name) => match typed {
                TExpr::Local(_) => true,
                TExpr::Static(s) | TExpr::Field(_, s) => self.syms.sym(s).name == name,
                TExpr::Module(_) => true,
                _ => literal,
            },
            Expr::Select(q, name) => match typed {
                TExpr::Field(tq, s) => self.syms.sym(s).name == name && self.told_as_written(q, tq),
                // An object named through its owner object (`Outer.Inner`): the selection's purity is its
                // qualifier's too (`exprPurity`'s `Select`): the owner without initialiser and named by its
                // own name. Through a package the reference has no pure path.
                TExpr::Module(c) => match (self.syms.class(c).owner, ast.expr(q)) {
                    (Owner::Class(o), Expr::Ident(n)) => {
                        self.syms.class(o).kind == ClassKind::Object
                            && self.syms.class(o).name == n
                            && self.syms.class(c).name == name
                            && self.no_inits(o)
                    }
                    _ => false,
                },
                _ => false,
            },
            Expr::Tuple(elems) => match typed {
                TExpr::New(c, args) if self.is_tuple_class(c) => self.told_each(elems, args),
                _ => false,
            },
            Expr::Lambda(..) | Expr::PolyLambda(..) => matches!(typed, TExpr::Lambda(..)),
            Expr::New(_, args) => match typed {
                TExpr::New(c, targs) => self.stable_constructor(c) && self.told_each(args, targs),
                _ => false,
            },
            Expr::Apply(f, args) | Expr::UsingApply(f, args) => {
                let callee = match ast.expr(f) {
                    Expr::TypeApply(g, _) => g,
                    _ => f,
                };
                let Expr::Ident(name) = ast.expr(callee) else { return false };
                match typed {
                    // A creation written without `new`: a case class's is its synthetic `apply`
                    // (`isPureSyntheticCaseApply`: the class's own purity), any other's the constructor's call.
                    TExpr::New(c, targs) => {
                        let made = if self.syms.class(c).mods & mods::CASE != 0 { self.case_apply_judged(c) } else { self.stable_constructor(c) };
                        self.syms.class(c).name == name && made && self.told_each(args, targs)
                    }
                    TExpr::CallStatic(s, targs) => {
                        let made = match self.syms.sym(s).owner {
                            Owner::Class(o) => self.syms.class(o).companion,
                            _ => None,
                        };
                        self.is_pure_synthetic_case_apply(s)
                            && made.is_some_and(|k| self.syms.class(k).name == name && self.case_apply_judged(k))
                            && self.told_each(args, targs)
                    }
                    _ => false,
                }
            }
            Expr::Infix(l, _, r, _) => (literal || matches!(typed, TExpr::Unary(..) | TExpr::Prim(..) | TExpr::StrConcat(..) | TExpr::ToStr(..))) && self.plain_operand(l) && self.plain_operand(r),
            Expr::Prefix(_, x) => (literal || matches!(typed, TExpr::Unary(..) | TExpr::Prim(..))) && self.plain_operand(x),
            _ => false,
        }
    }

    /// The arguments as written, each the value typed in its place (`told_as_written`); a list the typer
    /// filled or reordered (a default, a capture, an enclosing instance) is not held to the source.
    /// Whether a creation of `c` can be a pure expression to the reference, whose test is the constructor's
    /// flag (`TreeInfo.isPureApply`: `fn.symbol.isStableMember && fn.symbol.isConstructor`), by where the class
    /// comes from: a class of the module's sources has it from `Namer` where it runs no initialiser
    /// (`SymDenotations.setStableConstructor`: the port's purity of the creation decides); a class read from a
    /// pickle has it where the pickle marks its constructor `STABLE`; a class of another module's products is
    /// not told (their pickles write the flag by another rule); of the standard library's own text the
    /// assured classes alone (`Definitions.isAssuredNoInits`: `Some`, the tuples); a Java class and a facade
    /// never.
    fn stable_constructor(&self, c: ClassId) -> bool {
        let info = self.syms.class(c);
        if info.js != JsKind::Scala {
            return false;
        }
        if self.in_jar(info.file) {
            return !self.in_products(info.file) && info.read_ctor_stable;
        }
        self.is_program_file(info.file) || self.is_assured_no_inits(c)
    }

    /// Whether a case class's synthetic `apply` is judged by the class's purity as the port has it: not for a
    /// class of the standard library's own text, whose body is not scala-library's (`::` holds a `var` there),
    /// but the assured ones.
    fn case_apply_judged(&self, c: ClassId) -> bool {
        let file = self.syms.class(c).file;
        self.in_jar(file) || self.is_program_file(file) || self.is_assured_no_inits(c)
    }

    fn told_each(&mut self, written: ListRef, typed: ListRef) -> bool {
        if written.len != typed.len {
            return false;
        }
        let written: Vec<ExprId> = self.cur_ast().expr_list(written).to_vec();
        let typed: Vec<TExprId> = self.prog.expr_list(typed).to_vec();
        written.into_iter().zip(typed).all(|(w, t)| self.told_as_written(w, t))
    }

    /// An operand that is a literal, a name or an operation on such: what an operation folded to a constant
    /// was written with where the reference's operands are pure too (a selection's qualifier is judged, a
    /// call is none).
    fn plain_operand(&self, e: ExprId) -> bool {
        let ast = self.cur_ast();
        match ast.expr(e) {
            Expr::IntLit(_) | Expr::Number(_) | Expr::LongLit(_) | Expr::DoubleLit(_) | Expr::DecimalLit(_) | Expr::FloatLit(_) | Expr::BoolLit(_) | Expr::CharLit(_) | Expr::StringLit(_) | Expr::Ident(_) => true,
            Expr::Parens(x) | Expr::Prefix(_, x) => self.plain_operand(x),
            Expr::Infix(l, _, r, _) => self.plain_operand(l) && self.plain_operand(r),
            _ => false,
        }
    }

    /// Whether the block statement `te`, written `written`, is one the reference's `PureStats` removes
    /// (`transformBlock`'s `stat if !stat.symbol.isConstructor && isPureExpr(stat)`): pure by the port of
    /// `exprPurity` and a value the source wrote (`told_as_written`), of a kind whose typed node is the node
    /// the reference judges: a literal, a local, `this`, a function literal, an object's reference. A creation
    /// stays (the constructor's guard; a case class's `C(1)`, which the reference removes, is evaluated: no
    /// effect either way), and so does whatever the walk does not know: evaluated, the safe side for an effect.
    fn removed_as_written(&mut self, written: ExprId, te: TExprId) -> bool {
        let removable = matches!(
            self.prog.expr(te),
            TExpr::Int(_) | TExpr::Long(_) | TExpr::Double(_) | TExpr::Bool(_) | TExpr::Char(_) | TExpr::Str(_) | TExpr::Null
                | TExpr::Local(_) | TExpr::This | TExpr::Lambda(..) | TExpr::Module(_)
        );
        removable && self.told_as_written(written, te) && self.is_pure_expr(te)
    }

    /// Marks what `PureStats` removes of the block statement `te`, written `written` (`Program::removed_bits`):
    /// the statement where it is pure; of an ascribed block (`({ a; b }: T)`, `Typed(Block(stats, expr), _)`)
    /// its result where that is pure, the block's statements staying.
    #[inline]
    pub(super) fn mark_removed_statement(&mut self, written: ExprId, te: TExprId) {
        // Only a value of these kinds, an expansion's root or a block can be or hold what is removed: a call,
        // an assignment, a branch leave here.
        let candidate = matches!(
            self.prog.expr(te),
            TExpr::Int(_) | TExpr::Long(_) | TExpr::Double(_) | TExpr::Bool(_) | TExpr::Char(_) | TExpr::Str(_) | TExpr::Null
                | TExpr::Local(_) | TExpr::This | TExpr::Lambda(..) | TExpr::Module(_) | TExpr::Block(..)
        );
        if candidate || self.prog.is_expansion(te) {
            self.mark_removed_among(written, te);
        }
    }

    fn mark_removed_among(&mut self, written: ExprId, te: TExprId) {
        if self.removed_as_written(written, te) {
            self.prog.mark_removed(te);
            return;
        }
        // An inline parameter's read is its argument at each expansion, whose copy decides (`removed_copy`):
        // the body as it is written is evaluated nowhere.
        if self.inline_param_read(te) && self.told_as_written(written, te) {
            self.prog.mark_removed(te);
            return;
        }
        // The expansion of a plain inline method's call is ascribed its declared result
        // (`PrepareInlineable.wrapRHS`'s `Typed`): the same arm. Its result is a copy of the body's, judged
        // where the copy alone decides: a literal, a local, `this`, a function literal. An object's reference
        // there stays evaluated: how the body wrote it is not the copy's to say.
        if self.prog.is_expansion(te) && self.prog.is_ascribed(te) {
            let value = match self.prog.expr(te) {
                TExpr::Block(_, res) => res,
                _ => te,
            };
            let decided = matches!(
                self.prog.expr(value),
                TExpr::Int(_) | TExpr::Long(_) | TExpr::Double(_) | TExpr::Bool(_) | TExpr::Char(_) | TExpr::Str(_) | TExpr::Null | TExpr::Local(_) | TExpr::This | TExpr::Lambda(..)
            );
            if decided && self.is_pure_expr(value) {
                self.prog.mark_removed(value);
            }
            return;
        }
        let ast = self.cur_ast();
        let Expr::Typed(inner, _) = ast.expr(written) else { return };
        let Expr::Block(stmts) = ast.expr(inner) else { return };
        let Some(&Stmt::Expr(last)) = ast.stmt_list(stmts).last() else { return };
        let TExpr::Block(_, res) = self.prog.expr(te) else { return };
        if self.removed_as_written(last, res) {
            self.prog.mark_removed(res);
        }
    }

    /// Marks the statement `te` the typer makes in front of a constant where the reference's own test at that
    /// place is `isPureExpr` (`Erasure.Boxing.constant`: `if isPureExpr(tree) const else Block(tree :: Nil,
    /// const)`; `TreeInfo.constToLiteral`'s `{ pre; v }`): not evaluated where it is pure, judged where the
    /// typed node alone decides: a literal, a local, `this`, a function literal.
    pub(super) fn mark_removed_made(&mut self, te: TExprId) {
        let decided = matches!(
            self.prog.expr(te),
            TExpr::Int(_) | TExpr::Long(_) | TExpr::Double(_) | TExpr::Bool(_) | TExpr::Char(_) | TExpr::Str(_) | TExpr::Null | TExpr::Local(_) | TExpr::This | TExpr::Lambda(..)
        );
        if decided && self.is_pure_expr(te) {
            self.prog.mark_removed(te);
        }
    }

    /// Whether `te` reads an inline parameter, which stands for its argument.
    fn inline_param_read(&self, te: TExprId) -> bool {
        match self.prog.expr(te) {
            TExpr::Local(s) => {
                let info = self.syms.sym(s);
                info.kind == SymKind::Param && info.mods & mods::INLINE != 0 && !info.by_name
            }
            _ => false,
        }
    }

    /// Whether the copy `to` of the removed statement `from` is removed too. `PureStats` runs on the expansion,
    /// so the copy is judged by itself, by the port of `exprPurity`: a literal, `this`, a function literal; a
    /// local, which can be the caller's that an argument put in a parameter's place (a lazy one, a local given
    /// or object is no pure value: `refPurity`); the body's own object as the body wrote it; an object an
    /// argument put in a parameter's place, which the reference names by the argument's type (`tpd.ref` of its
    /// `TermRef`: an `Ident`, whatever the call wrote), unless the argument is ascribed, which the reference
    /// binds to a val (`Inliner.computeParamBindings`: no singleton type).
    pub(super) fn removed_copy(&mut self, from: TExprId, to: TExprId) -> bool {
        // Still an inline parameter (an inline method's body that calls another): its own argument decides.
        if self.inline_param_read(to) {
            return true;
        }
        let decided = match (self.prog.expr(from), self.prog.expr(to)) {
            (TExpr::Module(a), TExpr::Module(b)) => a == b,
            (TExpr::Module(_), _) => false,
            (_, TExpr::Module(_)) => !self.prog.is_ascribed(to),
            (_, TExpr::Int(_) | TExpr::Long(_) | TExpr::Double(_) | TExpr::Bool(_) | TExpr::Char(_) | TExpr::Str(_) | TExpr::Null | TExpr::Local(_) | TExpr::This | TExpr::Lambda(..)) => true,
            _ => false,
        };
        decided && self.is_pure_expr(to)
    }

    /// Marks the value `te`, written `written`, that the adaptation to `Unit` made the one statement of its
    /// block (`adapted`: `Block(te :: Nil, ())`) where `PureStats` removes it.
    pub(super) fn mark_removed_discard(&mut self, written: ExprId, te: TExprId, adapted: TExprId) {
        let TExpr::Block(stmts, res) = self.prog.expr(adapted) else { return };
        if !matches!(self.prog.expr(res), TExpr::Unit) || !matches!(self.prog.stmt_list(stmts), [TStmt::Expr(x)] if *x == te) {
            return;
        }
        self.mark_removed_statement(written, te);
    }

    /// A closure the typer made of a method's name is pure as the reference's `Closure` is.
    fn pure_closure(&mut self, te: TExprId) -> bool {
        use super::elaborate::Purity;
        self.expr_purity_under(te, Purity::IMPURE).at_least(Purity::PURE)
    }

    /// A function literal the program wrote, no ascription's closure.
    fn closure_as_written(&self, te: TExprId) -> bool {
        matches!(self.prog.expr(te), TExpr::Lambda(..)) && self.expr_marks.get(&te).map_or(true, |&m| m & super::MARK_ASCRIBED_CLOSURE == 0)
    }

    /// Where scalac's header places a message at the expression `e` as written, its tree's point
    /// (`report.warning(msg, original.srcPos)`): the bracket that opens an application's arguments, a
    /// selection's name, the expression's start for any other.
    fn written_point(&self, e: ExprId) -> Span {
        let ast = self.cur_ast();
        let span = ast.expr_span(e);
        let (from, selection) = match ast.expr(e) {
            Expr::Apply(f, _) | Expr::UsingApply(f, _) => (ast.expr_span(f).end, false),
            Expr::Select(q, _) => (ast.expr_span(q).end, true),
            _ => return span,
        };
        let text = self.source(self.env.file).text.as_bytes();
        let end = (span.end as usize).min(text.len());
        let mut at = (from as usize).min(end);
        let skip_space = |at: &mut usize| {
            while *at < end && text[*at].is_ascii_whitespace() {
                *at += 1;
            }
        };
        skip_space(&mut at);
        if selection {
            // The parentheses that close around the qualifier, then the dot.
            while at < end && text[at] == b')' {
                at += 1;
                skip_space(&mut at);
            }
            if at < end && text[at] == b'.' {
                at += 1;
                skip_space(&mut at);
            }
        }
        Span::new(at as u32, span.end.max(at as u32))
    }

    /// Where the statement `e` is placed as written (`checkStatementPurity`'s `original.srcPos`): at the
    /// parenthesis of one written in parentheses, at an infix operation's operator (`Desugar.binop`'s
    /// `Select(l, op)`), else as `written_point`.
    fn statement_point(&self, e: ExprId) -> Span {
        let ast = self.cur_ast();
        let text = self.source(self.env.file).text.as_bytes();
        if let Some((outer, _)) = ast.written_arg(e) {
            if text.get(outer.start as usize) == Some(&b'(') {
                return outer;
            }
        }
        if let Expr::Infix(_, op, _, op_end) = ast.expr(e) {
            let span = ast.expr_span(e);
            let start = op_end.wrapping_sub(self.name_str(op).len() as u32);
            if op_end != crate::ast::NO_END && start >= span.start && op_end <= span.end {
                return Span::new(start, span.end);
            }
        }
        self.written_point(e)
    }

    /// Where a discarded value `e` is placed: the typed tree's point, which for an operation folded to a
    /// constant is its start as written, its left operand's parentheses included, else as `written_point`.
    fn discard_point(&self, e: ExprId) -> Span {
        let ast = self.cur_ast();
        let mut left = e;
        let mut start = None;
        while let Expr::Infix(l, ..) = ast.expr(left) {
            if let Some((outer, _)) = ast.written_arg(l) {
                start = Some(outer.start);
                break;
            }
            start = Some(ast.expr_span(l).start);
            left = l;
        }
        match start {
            Some(start) => Span::new(start.min(ast.expr_span(e).start), ast.expr_span(e).end),
            None => self.written_point(e),
        }
    }

    /// The expression a block ends with, where the warning about its value points.
    pub(super) fn result_expr(&self, e: ExprId) -> ExprId {
        let ast = self.cur_ast();
        match ast.expr(e) {
            Expr::Parens(inner) => self.result_expr(inner),
            Expr::Block(stmts) => match ast.stmt_list(stmts).last() {
                Some(&Stmt::Expr(last)) => self.result_expr(last),
                _ => e,
            },
            _ => e,
        }
    }

    /// Whether `t` is a type parameter whose bound erases to a primitive (`A <: Int`), which `TypeErasure`
    /// erases to that primitive: a value expected as it is consumed as the primitive.
    #[inline]
    fn param_erases_to_primitive(&mut self, t: TypeId) -> bool {
        match self.types.get(t) {
            Type::Param(p) => {
                let upper = self.syms.tparam(p).upper;
                upper != crate::types::ANY && self.erased_primitive(upper).is_some()
            }
            _ => false,
        }
    }

    /// The value adapted to the expected type, with the type it has then: its own where it
    /// conforms as it stands by subtyping, the expected one where an adaptation gave it that.
    pub fn adapt_typed(&mut self, te: TExprId, actual: TypeId, expected: TypeId, span: Span) -> (TExprId, TypeId) {
        let exp = self.deref_canonical(expected);
        // An argument typed before its parameter was known, of the parameter's primitive type.
        let te = if self.is_primitive_type_id(exp) || self.param_erases_to_primitive(exp) { self.unbox_erased(te, actual) } else { te };
        if exp == self.b.t_unit {
            let act = self.deref_canonical(actual);
            if act == self.b.t_unit || act == NOTHING {
                return (te, expected);
            }
            // A context function's value is applied first (`Typer.adaptNoArgsOther` inserts the `apply` before
            // `adaptToSubType` drops the type): what is dropped is its result.
            if let Some((applied, ty)) = self.apply_context_function(te, actual, exp, span) {
                return self.adapt_typed(applied, ty, expected, span);
            }
            let stmts = self.prog.stmts.push_slice(&[TStmt::Expr(te)]);
            let unit = self.prog.add(TExpr::Unit);
            return (self.prog.add(TExpr::Block(stmts, unit)), expected);
        }
        if self.same_type(actual, exp) && !self.is_unresolved_member(actual) {
            return (te, expected);
        }
        // A constant where its class is expected, the commonest adaptation of a literal.
        if matches!(self.types.get(actual), Type::Lit(_)) && self.widen_lit(self.canon(actual)) == exp {
            return (te, actual);
        }
        if let Some((applied, ty)) = self.apply_context_function(te, actual, exp, span) {
            return self.adapt_typed(applied, ty, expected, span);
        }
        let actual = self.capture_wildcards_in(te, actual);
        let mark = self.snapshot();
        // A stable path is compared as the path (`tree.tpe` a `TermRef`): an alias at the head
        // of its type stays a variable's bound.
        self.alias_bound_as_path = self.is_stable_path(te);
        if self.is_sub(actual, expected) {
            return (te, actual);
        }
        self.rollback(&mark);
        if let Some(te) = self.named_to_tuple(te, actual, exp) {
            return (te, expected);
        }
        // A value typed ahead of the context function type expected of it (an argument typed
        // for overload resolution) is wrapped in one, as `type_expr` wraps the expression; an
        // argument an attempt adapts as an earlier one cached it (`state::ArgCache`) is not, as
        // dotty's `adapt` wraps no typed tree.
        if let Some((ptys, ret)) = self.as_context_function(exp) {
            if self.as_context_function(actual).is_none() && !self.retry_typed.contains_key(&te) {
                let syms: Vec<SymId> = ptys.iter().enumerate().map(|(i, &t)| self.indexed_local("contextual", i as u32 + 1, t, span)).collect();
                let ret = self.context_result(exp, &syms, ret);
                let inner = self.adapt(te, actual, ret, span);
                let l = self.prog.syms(&syms);
                let wrapped = self.prog.add(TExpr::Lambda(l, inner));
                let ty = self.closure_type(true, &syms, &ptys, ret, span);
                self.prog.set_type(wrapped, ty);
                return (wrapped, expected);
            }
        }
        if self.conforms_as_path(te, exp) || self.conforms_as_literal(te, actual, exp) {
            return (te, expected);
        }
        self.rollback(&mark);
        if self.conforms_as_anon(te, exp) {
            return (te, expected);
        }
        self.rollback(&mark);
        // An eta-expansion typed ahead of the trait with a single abstract method expected of
        // it (an argument typed for overload resolution, `map(f)` for a `SAM[Int, T]`) still
        // implements the trait, and so does a function literal an attempt adapts as an earlier
        // one cached it (dotty's `adapt` of a closure); a value of function type does not, as
        // under scalac.
        let sam_convertible = self.eta_expansions.get(&te).is_some_and(|&(_, own)| own) || (self.retry_typed.contains_key(&te) && matches!(self.prog.expr(te), TExpr::Lambda(..)));
        if let (true, Some((params, _))) = (sam_convertible, self.as_function(actual)) {
            if let Some((trait_ty, method, sig, subst)) = self.sam_method(exp, params.len()) {
                let sam_params: Vec<TypeId> = sig.clauses[0].params.iter().map(|p| self.types.subst(p.ty, &subst)).collect();
                let sam_ret = self.types.subst(sig.ret, &subst);
                let sam_fn = self.fun_type(&sam_params, sam_ret);
                let inner = self.snapshot();
                if self.is_sub(actual, sam_fn) {
                    return (self.sam_from_function(trait_ty, method, sig, subst, te, actual, span).0, expected);
                }
                self.rollback(&inner);
            }
        }
        // A path's singleton, an export's stable forwarder of a val among them (`Facade.n` of
        // type `Impl.n.type`), widens to its underlying type first, as dotty's adaptation reads
        // `tree.tpe.widen` before the numeric widening.
        let act = self.widen_path(actual);
        let act = self.widen_lit(act);
        let exp_shape = self.deref_alias(exp);
        // An opaque type its scope sees through (`opaque type Volume = Double` in its companion)
        // takes the literal its alias takes, as the alias is the type there.
        let seen_through = self.opaque_underlying(exp_shape).map(|u| self.deref_alias(u));
        let exp_shape = seen_through.unwrap_or(exp_shape);
        // `adaptToSubType`'s `x.convertTo(pt)`: the expected type itself (its `classBound` strips a `Null` alternative
        // alone, `constant_class_bound`); a union's numeric member is the view's (`int2long` under `Long | String`).
        let pt = seen_through.unwrap_or(exp);
        let target = match self.types.get(exp_shape) {
            Type::Union(..) => self.numeric_member(exp_shape).unwrap_or(exp),
            _ => pt,
        };
        if let Some((converted, ty)) = self.convert_constant(te, actual, act, pt, expected, span) {
            self.note_conversion_layer(te, converted);
            return (converted, ty);
        }
        if let Some(widened) = self.widen_numeric(te, act, target) {
            self.note_conversion_layer(te, widened);
            // Under a union the widening is the view to its numeric member (`int2double` under `Double | String`),
            // whose result is the adapted tree's type.
            let ty = if matches!(self.types.get(exp_shape), Type::Union(..)) { target } else { expected };
            return (widened, ty);
        }
        // A literal's narrowing is `convertTo`'s too: by the expected type's class bound (an `Int` or a `Char` alone
        // narrows).
        if act == self.b.t_int || act == self.b.t_char {
            let bound = self.constant_class_bound(pt);
            if let Some(narrowed) = self.narrow_literal(te, act, bound) {
                return (narrowed, expected);
            }
        }
        if let Type::Var(v) = self.types.get(exp) {
            if let Some(converted) = self.widen_to_bound(te, act, v, expected) {
                return (converted, expected);
            }
            if let Some(converted) = self.convert_to_var_bound(te, actual, v, expected, span) {
                return (converted, expected);
            }
        }
        if let Some(converted) = self.convert_to(te, actual, expected, span, true) {
            return (converted, expected);
        }
        // A conversion may take the number widened, as it takes an argument: `Byte.MinValue`
        // where an `implicit def` converts an `Int`.
        if self.is_numeric(act).is_some() {
            for wide in [self.b.t_int, self.b.t_long, self.b.t_float, self.b.t_double] {
                let Some(widened) = self.widen_numeric(te, act, wide) else { continue };
                if let Some(converted) = self.convert_to(widened, wide, expected, span, false) {
                    return (converted, expected);
                }
            }
        }
        // Variables the value's type or the expected one holds open are instantiated and the
        // value adapted again (`adaptToSubType`'s `recover`, `canDefineFurther`): `W[?T]` against
        // a `C[true]` that `W[T]` extends as a `C[Foo[T]]`, a match teq reduces only over an
        // instantiated `T`.
        if self.can_define_further(actual) || self.can_define_further(expected) {
            let actual = self.zonk(actual);
            return self.adapt_typed(te, actual, expected, span);
        }
        // Against a singleton type a path is shown as the path it is.
        let found = match self.path_of(te) {
            Some(p) if self.types.has_paths(exp) => p,
            _ => actual,
        };
        let (shown_found, shown_expected, fbounded) = self.reported_mismatch(found, expected);
        let (found_text, expected_text) = self.show_pair(shown_found, shown_expected);
        let mut notes = MismatchNotes::default();
        // No conversion was tried to `AnyVal` or `AnyRef` itself (`convert_to_typed`): the reference's
        // `TooUnspecific` note (typer/Implicits.scala).
        if exp == self.b.t_any_val || exp == self.b.t_any_ref {
            notes.notes.push(format!("Note that implicit conversions were not tried because the result of an implicit conversion\nmust be more specific than {}", self.show(expected)));
        }
        notes.trace = self.match_type_note(actual, expected);
        let msg = mismatch_message(&found_text, &expected_text, &notes);
        let at = self.diags.items.len();
        self.error_unless_unknown(span, msg.clone(), &[found, expected]);
        if self.logging > 0 {
            self.mismatches.push((at, span, expected));
        }
        // Under an application its variables may be instantiated yet: the message is rendered
        // again when the application's typing ends, as dotty renders a message with the
        // constraint of the attempt it was reported in, whose instances count and whose open
        // variables show their bounds; one F-bounded shows the variable, as it does.
        if self.app_depth > 0 && !fbounded && self.diags.items.len() > at && (self.types.has_vars(found) || self.types.has_vars(expected)) {
            self.mismatch_renders.push((at, msg, found, expected, notes, self.app_depth));
        }
        (te, expected)
    }

    /// The types a mismatch is reported with (dotty's `TypeMismatch.msg`, its `reported` map):
    /// an open variable of the required type its upper bound, of the found type its lower bound,
    /// through the arguments by their variance (`Required: Nothing` for the `B` of `x -> x`
    /// that the expected result bounds); the types as they are where the bounds conform or one
    /// is F-bounded.
    /// Whether the bounds were F-bounded comes third.
    pub(super) fn reported_mismatch(&mut self, found: TypeId, expected: TypeId) -> (TypeId, TypeId, bool) {
        if !self.types.has_vars(found) && !self.types.has_vars(expected) {
            return (found, expected, false);
        }
        let mut fbounded = false;
        let found1 = self.reported_type(found, 1, 0, &mut fbounded);
        let expected1 = self.reported_type(expected, -1, 0, &mut fbounded);
        let mark = self.snapshot();
        let conforms = self.is_sub(found1, expected1);
        self.rollback(&mark);
        if conforms || fbounded {
            (found, expected, fbounded)
        } else {
            (found1, expected1, false)
        }
    }

    /// `reported` of `t` at `variance`: an open variable its full upper bound below zero, its
    /// full lower bound above, itself at zero.
    fn reported_type(&mut self, t: TypeId, variance: i8, depth: u32, fbounded: &mut bool) -> TypeId {
        if depth > 16 || !self.types.has_vars(t) {
            return t;
        }
        let t = self.deref(t);
        // A retained form first: what it is made over at this depth and its record's types as its parts (an alias's
        // arguments in an invariant place), the form over them.
        if self.semantic {
            if let Some((under, r)) = self.types.form_of(t) {
                return self.reported_type_form(t, variance, depth, fbounded, under, r);
            }
        }
        let d = depth + 1;
        match self.types.get(t) {
            Type::Var(v) if variance != 0 => {
                let bounds = if variance < 0 { self.upper_bounds_through_vars(v) } else { self.tvars[v].lower.clone() };
                let bounds: Vec<TypeId> = bounds.into_iter().map(|b| self.zonk(b)).collect();
                if bounds.iter().any(|&b| self.occurs(v, b)) {
                    *fbounded = true;
                    return t;
                }
                let bound = if variance < 0 {
                    bounds.into_iter().reduce(|a, b| self.types.inter(a, b)).unwrap_or(ANY)
                } else {
                    bounds.into_iter().reduce(|a, b| self.types.union(a, b)).unwrap_or(NOTHING)
                };
                self.reported_type(bound, variance, d, fbounded)
            }
            Type::Class(c, args) => {
                let items = self.types.items(args).to_vec();
                self.unmade_read(c, self.types.items(args).len());
                let tparams = self.syms.class(c).tparams.clone();
                let mapped: Vec<TypeId> = items
                    .iter()
                    .enumerate()
                    .map(|(i, &a)| {
                        let own = tparams.get(i).map_or(0, |&p| self.syms.tparam(p).variance);
                        self.reported_type(a, variance * own, d, fbounded)
                    })
                    .collect();
                if mapped == items { t } else { self.types.class(c, &mapped) }
            }
            Type::Union(a, b, _) => {
                let (x, y) = (self.reported_type(a, variance, d, fbounded), self.reported_type(b, variance, d, fbounded));
                if (x, y) == (a, b) { t } else { self.types.union(x, y) }
            }
            Type::Inter(a, b) => {
                let (x, y) = (self.reported_type(a, variance, d, fbounded), self.reported_type(b, variance, d, fbounded));
                if (x, y) == (a, b) { t } else { self.types.inter(x, y) }
            }
            _ => t,
        }
    }

    #[cold]
    #[inline(never)]
    fn reported_type_form(&mut self, t: TypeId, variance: i8, depth: u32, fbounded: &mut bool, under: TypeId, r: crate::types::RetainId) -> TypeId {
        let types = self.types.clone();
        let nu = self.reported_type(under, variance, depth, fbounded);
        let nr = types.map_retention(r, &mut |x| self.reported_type(x, 0, depth + 1, fbounded));
        types.form_over(t, under, r, nu, nr)
    }

    pub fn adapt(&mut self, te: TExprId, actual: TypeId, expected: TypeId, span: Span) -> TExprId {
        self.adapt_typed(te, actual, expected, span).0
    }

    /// A value of type `A ?=> B` where a `B` is expected is applied to the given `A` in scope,
    /// as in Scala.
    #[inline]
    fn apply_context_function(&mut self, te: TExprId, actual: TypeId, expected: TypeId, span: Span) -> Option<(TExprId, TypeId)> {
        let (ptys, ret) = self.as_context_function(actual)?;
        self.apply_context_function_to(te, actual, expected, ptys, ret, span)
    }

    /// `apply_context_function` of a value whose type is the context function `ptys ?=> ret`.
    #[inline(never)]
    pub(super) fn apply_context_function_to(&mut self, te: TExprId, actual: TypeId, expected: TypeId, ptys: Vec<TypeId>, ret: TypeId, span: Span) -> Option<(TExprId, TypeId)> {
        // An opaque type is its context function type where it is transparent, as dotty's
        // `isContextFunctionType` sees it there through the alias.
        let exp = self.deref(expected);
        let seen = self.opaque_underlying(exp).unwrap_or(exp);
        if expected == ERROR || self.as_context_function(seen).is_some() {
            return None;
        }
        // dotty's `adaptNoArgsOther` inserts the `apply` whatever the search finds, but on a
        // contextual closure as written (`isContextualClosure`): a `?=>` literal passed as `Any`
        // stays the function, its body not run, whatever givens are in scope. An ascription's
        // closure is none (`true: (Int ?=> Boolean)`, `(1: (Int ?=> Int))`): it is applied, and a
        // context function no given applies is an error (E172), not a value that conforms as it
        // stands, reported where the inserted application's arguments go, at the end of the value.
        if self.closure_as_written(te) {
            return None;
        }
        let mut args = Vec::with_capacity(ptys.len());
        for &p in &ptys {
            let arg = match self.resolve_given(p, span) {
                Some(arg) => arg,
                None => {
                    let msg = match self.given_ambiguity.take() {
                        Some(m) => m,
                        None => self.no_given_message(p, Some(super::apply::GivenParam::OfFunction(actual))),
                    };
                    let msg = msg + &self.given_failure_notes();
                    self.given_failure_error(Span::new(span.end, span.end), msg, p);
                    self.prog.add(TExpr::Unit)
                }
            };
            args.push(arg);
        }
        let ret = self.applied_named_result(actual, &args, &ptys).unwrap_or(ret);
        let l = self.prog.list(&args);
        let call = self.prog.add(TExpr::CallClosure(te, l));
        self.prog.set_type(call, ret);
        Some((call, ret))
    }

    /// A definition's initialiser or body of a context function type, where the definition
    /// declares no type, applied to the givens in scope: dotty's `adaptNoArgsOther` inserts the
    /// `apply` against an expected type that is no context function's, the wildcard of an inferred
    /// one among them; a context function literal (`isContextualClosure`) stays the function.
    /// One whose value comes out of a block or a branch is left as it is: dotty applies it where
    /// that result is typed, inside the scope of the block's givens, which is gone here.
    #[inline]
    pub(super) fn apply_inferred_context(&mut self, e: ExprId, te: TExprId, ty: TypeId) -> (TExprId, TypeId) {
        // Most definitions have a class's type that is no context function (an alias is no
        // class type here), told apart before anything else is read.
        if let Type::Class(c, _) = self.types.get(ty) {
            if !self.is_context_function_class(c) {
                return (te, ty);
            }
        }
        self.apply_inferred_context_rest(e, te, ty)
    }

    #[inline(never)]
    fn apply_inferred_context_rest(&mut self, e: ExprId, te: TExprId, ty: TypeId) -> (TExprId, TypeId) {
        self.sync_arity_if_stale();
        let shape = self.deref(ty);
        match self.types.get(shape) {
            Type::Class(c, _) if self.is_context_function_class(c) => {}
            // What may stand for one: an alias, an open variable, a function type with named
            // parameters.
            Type::Alias(..) | Type::Var(_) | Type::AppVar(..) | Type::Refined(..) => {}
            _ => return (te, ty),
        }
        if self.context_closure_literal(e) || self.compound_result(e) {
            return (te, ty);
        }
        let span = self.cur_ast().expr_span(e);
        self.apply_context_function(te, ty, ANY, span).unwrap_or((te, ty))
    }

    fn compound_result(&self, e: ExprId) -> bool {
        match self.cur_ast().expr(e) {
            Expr::Block(_) | Expr::If(..) | Expr::Match(..) | Expr::Try(_) | Expr::For(..) => true,
            Expr::Parens(inner) => self.compound_result(inner),
            _ => false,
        }
    }

    fn context_closure_literal(&self, e: ExprId) -> bool {
        let ast = self.cur_ast();
        match ast.expr(e) {
            Expr::Lambda(params, _) => ast.lambda_params[params.range()].first().is_some_and(|p| p.contextual),
            Expr::Parens(inner) => self.context_closure_literal(inner),
            _ => false,
        }
    }

    /// A stable expression has its singleton type as well as the widened one it was typed
    /// with, which is what a singleton expected type asks for (`val b: a.type = a`).
    pub(super) fn conforms_as_path(&mut self, te: TExprId, expected: TypeId) -> bool {
        match self.path_of(te) {
            Some(p) => self.is_sub(p, expected),
            None => false,
        }
    }

    /// A literal has its literal type as well, which a `Singleton` expected of it asks for
    /// (`val x: AnyRef & Singleton = "abc"`).
    fn conforms_as_literal(&mut self, te: TExprId, actual: TypeId, expected: TypeId) -> bool {
        if !matches!(self.prog.expr(te), TExpr::Int(_) | TExpr::Long(_) | TExpr::Double(_) | TExpr::Bool(_) | TExpr::Char(_) | TExpr::Str(_)) || !self.bounded_by_singleton(expected) {
            return false;
        }
        let Some(v) = self.fold_constant(te) else { return false };
        let lit = self.types.lit(v);
        if self.widen_lit(lit) != self.deref(actual) {
            return false;
        }
        let mark = self.snapshot();
        if self.is_sub(lit, expected) {
            return true;
        }
        self.rollback(&mark);
        false
    }

    /// An anonymous class instance has the members its body defines, which a refinement type
    /// expected of it asks for (`val s: AnyRef { def m: Int } = new AnyRef { def m = 1 }`).
    fn conforms_as_anon(&mut self, te: TExprId, expected: TypeId) -> bool {
        if !matches!(self.types.get(expected), Type::Refined(..) | Type::Rec(_)) {
            return false;
        }
        let mut e = te;
        while let TExpr::Block(_, inner) = self.prog.expr(e) {
            e = inner;
        }
        match self.prog.expr(e) {
            TExpr::New(c, _) if self.syms.class(c).kind == ClassKind::Anon => {
                let own = self.types.class(c, &[]);
                if self.is_sub(own, expected) {
                    return true;
                }
                // A library body's anonymous class refining a `val` over the enclosing class's
                // path (`new Inspector(..) { val qctx: qctx.type = Inspector.this.qctx }` for an
                // `Inspector { val qctx: qctx.type }`): teq's `Inspector.this` inside a subclass
                // is the subclass's own, so the members are taken as scalac checked them.
                self.is_body_file(self.env.file) && self.anon_defines_refinement(own, expected)
            }
            _ => false,
        }
    }

    fn anon_defines_refinement(&mut self, own: TypeId, expected: TypeId) -> bool {
        let (parent, rs) = self.types.refinements_of(expected);
        if !self.is_sub(own, parent) {
            return false;
        }
        rs.into_iter().all(|r| match self.types.refinement(r) {
            Refinement::Term(name, ..) | Refinement::Val(name, ..) => self.find_member(own, name).is_some(),
            _ => self.refinement_holds(own, parent, r),
        })
    }

    /// An `Int` literal whose value fits narrows to the `Byte`, `Short` or `Char` expected, and
    /// is a `Float` where one is expected, as scalac folds it; a `Char` literal narrows to the
    /// `Byte` or `Short` it fits (`Array[Byte]('G', 'I')`).
    fn narrow_literal(&mut self, te: TExprId, act: TypeId, target: TypeId) -> Option<TExprId> {
        let (act, target) = (self.canon(act), self.canon(target));
        // A plain call of a constant type still pending is its literal for the narrowing, as
        // scalac's typer folds it: expanded first; one of `Int` is no
        // constant, and one the narrowing does not take stays pending. One whose expansion failed,
        // negated or not, narrows by its type, its error the program's (`state::release_held`),
        // as scalac reports that error alone.
        let b = &self.b;
        let narrows = [b.t_byte, b.t_short, b.t_char, b.t_float].contains(&target) && (act == b.t_int || act == b.t_char);
        let call = match self.prog.expr(te) {
            TExpr::Unary(UnOp::IntNeg, inner) => inner,
            _ => te,
        };
        if narrows && self.pending_type(call).and_then(|t| self.fold_type(t)).is_some() && self.expand_pending_in(&[call]).is_some() {
            self.prog.set_type(te, target);
            return Some(te);
        }
        if act == self.b.t_char {
            let TExpr::Char(c) = self.prog.expr(te) else { return None };
            let fits = (target == self.b.t_byte && c <= i8::MAX as u16) || (target == self.b.t_short && c <= i16::MAX as u16);
            if !fits {
                return None;
            }
            self.prog.exprs[te.idx()] = TExpr::Int(c as i32);
            self.prog.set_type(te, target);
            return Some(te);
        }
        if act != self.b.t_int {
            return None;
        }
        let TExpr::Int(v) = self.prog.expr(te) else { return None };
        let b = &self.b;
        let fits = if target == b.t_byte {
            i8::try_from(v).is_ok()
        } else if target == b.t_short {
            i16::try_from(v).is_ok()
        } else if target == b.t_char {
            u16::try_from(v).is_ok()
        } else if target == b.t_float {
            self.prog.exprs[te.idx()] = TExpr::Double(v as f32 as f64);
            true
        } else {
            false
        };
        if !fits {
            return None;
        }
        if target == self.b.t_char {
            self.prog.exprs[te.idx()] = TExpr::Char(v as u16);
        }
        self.prog.set_type(te, target);
        Some(te)
    }

    /// The error of a number out of its type's range (`FromDigits.NumberTooLarge` and
    /// `NumberTooSmall`, which dotty's `Typer.typedNumber` reports).
    /// An integer literal's digits as `typedNumber` reads them, from the source text of the file typed: the separators
    /// and a `0x` or `0b` out, the sign of a folded `-` in, with the radix.
    pub(super) fn number_digits(&self, n: crate::ast::NumberLit) -> (String, i64) {
        let text = self.source(self.env.file).text.get(n.digits.start as usize..n.digits.end as usize).unwrap_or("0");
        crate::digits::literal_digits(text, n.neg)
    }

    fn number_range(&mut self, large: bool, small: bool, span: Span) {
        if large {
            self.error(span, "number too large");
        } else if small {
            self.error(span, "number too small");
        }
    }

    /// A numeric value for an open variable bounded above by a wider numeric class widens to
    /// that class, which becomes the variable's lower bound: `Some(1)` for an `Option[Long]`.
    fn widen_to_bound(&mut self, te: TExprId, act: TypeId, v: TVarId, expected: TypeId) -> Option<TExprId> {
        let target = self.numeric_upper_bound(v, true)?;
        if !self.numeric_widening(act, target) {
            return None;
        }
        let mark = self.snapshot();
        if !self.is_sub(target, expected) {
            self.rollback(&mark);
            return None;
        }
        // The conversion happens here, not again when the variable is solved.
        if let Some(entry) = self.pending_widenings.iter_mut().rev().find(|(e, _, _)| *e == te) {
            entry.1 = target;
        }
        self.widen_numeric(te, act, target)
    }

    /// The numeric class among the upper bounds of `v`, also through variables bounded by it
    /// and as the one numeric member of a union bound.
    /// The numeric class an open variable is bounded by from above, through the variables it is bounded by; a union
    /// bound its one numeric member where `unions` (the view's, `numeric_member`), else its class symbol's where that
    /// is numeric (a constant's `classBound`).
    fn numeric_upper_bound(&mut self, v: TVarId, unions: bool) -> Option<TypeId> {
        if self.tvars[v].upper.is_empty() {
            return None;
        }
        let mut vars = vec![v];
        for _ in 0..4 {
            let mut next = Vec::new();
            for v in vars {
                for i in 0..self.tvars[v].upper.len() {
                    let u = self.tvars[v].upper[i];
                    // A bound keeps the retained forms (`is_sub`): read as its canonical type, the class a number takes.
                    let u = self.deref_canonical(u);
                    match self.types.get(u) {
                        Type::Var(w) => next.push(w),
                        Type::Union(..) if unions => {
                            if let Some(m) = self.numeric_member(u) {
                                return Some(m);
                            }
                        }
                        Type::Union(..) => {
                            if let Some(c) = self.class_symbol(u) {
                                let t = self.types.class(c, &[]);
                                if self.is_numeric(t).is_some() {
                                    return Some(t);
                                }
                            }
                        }
                        _ if self.is_numeric(u).is_some() => return Some(u),
                        _ => {}
                    }
                }
            }
            if next.is_empty() {
                return None;
            }
            vars = next;
        }
        None
    }

    /// The numeric class of a union that has exactly one, which is what a number expected to be
    /// `Double | String` or `Double | Unit` converts to, as scalac's numeric conversions take it
    /// there.
    pub(super) fn numeric_member(&mut self, union: TypeId) -> Option<TypeId> {
        let mut pending = vec![union];
        let mut found = None;
        while let Some(t) = pending.pop() {
            let t = self.deref(t);
            let numeric = match self.types.get(t) {
                Type::Union(a, b, _) => {
                    pending.extend([a, b]);
                    continue;
                }
                // An open member bounded by a numeric class stands for that class.
                Type::Var(v) => match self.numeric_upper_bound(v, true) {
                    Some(u) => u,
                    None => continue,
                },
                _ if self.is_numeric(t).is_some() => t,
                _ => continue,
            };
            match found {
                Some(f) if f != numeric => return None,
                _ => found = Some(numeric),
            }
        }
        found
    }

    /// A literal has its constant type, as dotty's `TypeAssigner.assignType(Literal)` gives it
    /// (`(1 : Int)`); an inferred type widens it where it is instantiated
    /// (`ConstraintHandling.widenInferred`), so `List(1)` is a `List[Int]` and `val x = 1` an `Int`.
    /// `adaptToSubType`'s constant conversion (`typer/Typer.scala` 4950-4963): a tree whose type is a numeric constant
    /// (`widenTermRefExpr.normalized`) takes `Constant.convertTo(pt)` (`core/Constants.scala` 151-190) where it gives
    /// one: 165-167 an expected singleton takes none; 169 the target `classBound(pt)` (`constant_class_bound`); 170 the same
    /// class none (the tree conforms); 172-177 a `Byte`, `Short` or `Char` of an `Int`-range constant within its range
    /// (`isByteRange` 30, `isShortRange` 31, `isCharRange` 32); 178-179 an `Int` of an `Int`-range one (33); 180-181 a
    /// `Long` of a `Long`-range one (34); a `Float` of a `Float`-range one (35); a `Double` of any number (36); else none.
    /// E167 where an `Int` or a `Long` to a `Float` or a `Long` to a `Double` loses digits (4955-4960). The tree is
    /// `adaptConstant`'s (4935-4944, `adapt_constant_node`), a widening's the widened node (`widen_numeric`, the value
    /// the same); its type the converted constant's (teq has no `Byte` or `Short` constant type: the class, the value in
    /// the literal node).
    #[inline(never)]
    fn convert_constant(&mut self, te: TExprId, actual: TypeId, act: TypeId, target: TypeId, expected: TypeId, span: Span) -> Option<(TExprId, TypeId)> {
        use super::prims::{R_BYTE, R_CHAR, R_DOUBLE, R_FLOAT, R_INT, R_LONG, R_SHORT};
        let constant = self.widen_path(actual);
        let constant = self.normalize(constant);
        let Type::Lit(l) = self.types.get(constant) else {
            return None;
        };
        let exp = self.deref(expected);
        if matches!(self.types.get(exp), Type::Lit(_) | Type::Term(_) | Type::Select(..)) {
            return None;
        }
        let bound = self.constant_class_bound(target);
        let rank = self.is_numeric(bound)?;
        let v = self.types.lit_val(l);
        let (source, int) = match v {
            LitVal::Int(i) => (R_INT, Some(i)),
            LitVal::Byte(b) => (R_BYTE, Some(b as i32)),
            LitVal::Short(h) => (R_SHORT, Some(h as i32)),
            LitVal::Char(c) => (R_CHAR, Some(c as i32)),
            LitVal::Long(_) => (R_LONG, None),
            LitVal::Float(_) => (R_FLOAT, None),
            LitVal::Double(_) => (R_DOUBLE, None),
            _ => return None,
        };
        if source == rank {
            return None;
        }
        let converted = match rank {
            R_BYTE => LitVal::Byte(i8::try_from(int?).ok()?),
            R_SHORT => LitVal::Short(i16::try_from(int?).ok()?),
            R_CHAR => LitVal::Char(u16::try_from(int?).ok()?),
            R_INT => LitVal::Int(int?),
            R_LONG => LitVal::Long(match v {
                LitVal::Long(l) => l,
                _ => int? as i64,
            }),
            R_FLOAT => match v {
                LitVal::Double(_) => return None,
                LitVal::Long(l) => LitVal::Float((l as f32).to_bits()),
                LitVal::Float(_) => v,
                _ => LitVal::Float((int? as f32).to_bits()),
            },
            R_DOUBLE => match v {
                LitVal::Float(f) => LitVal::Double((f32::from_bits(f) as f64).to_bits()),
                LitVal::Long(l) => LitVal::Double((l as f64).to_bits()),
                LitVal::Double(_) => v,
                _ => LitVal::Double((int? as f64).to_bits()),
            },
            _ => return None,
        };
        // `adaptToSubType` 4955-4960: by the expected type's `classSymbol`, not the bound converted to (`Float | Null`'s is
        // its join's, no `Float`).
        let cls = self.class_symbol(target);
        let (float, double) = (Some(self.b.float), Some(self.b.double));
        let lossy = match v {
            LitVal::Int(i) => cls == float && (i as f32) as i32 != i,
            LitVal::Long(l) => (cls == float && (l as f32) as i64 != l) || (cls == double && (l as f64) as i64 != l),
            _ => false,
        };
        if lossy {
            // The expected type as the message prints it once inference is over: an open variable's class (dotty's
            // message renders its `TypeVar` instantiated).
            let d = self.deref(target);
            let open = matches!(self.types.get(d), Type::Var(_));
            let to = match (open, cls) {
                (true, Some(c)) => {
                    let t = self.types.class(c, &[]);
                    self.show(t)
                }
                _ => self.show(target),
            };
            let from = self.show(act);
            self.warn_lossy_constant(&from, &to, span);
        }
        let ty = if matches!(rank, R_BYTE | R_SHORT) { bound } else { self.literal_type(converted) };
        if self.numeric_widening(act, bound) {
            let widened = self.widen_numeric(te, act, bound)?;
            return Some((widened, ty));
        }
        // A plain inline call still pending narrows as `narrow_literal` expands it.
        if self.is_pending_call(te) {
            return None;
        }
        let node = self.adapt_constant_node(te, converted, bound);
        Some((node, ty))
    }

    /// `adaptConstant(tree, tpe)` (`typer/Typer.scala` 4935-4944): a literal takes the converted value; a block its
    /// result adapted; an idempotent tree (a stable path) the literal alone; any other tree evaluated, then the literal
    /// (`Block(tree :: Nil, lit)`), once. Typed as the class `class`.
    fn adapt_constant_node(&mut self, te: TExprId, v: LitVal, class: TypeId) -> TExprId {
        let lit = match v {
            LitVal::Int(i) => TExpr::Int(i),
            // A narrowed constant's literal: the integer typed by its class (`narrowed_literal` reads its tag back).
            LitVal::Byte(b) => TExpr::Int(b as i32),
            LitVal::Short(h) => TExpr::Int(h as i32),
            LitVal::Char(c) => TExpr::Char(c),
            LitVal::Long(l) => TExpr::Long(l),
            LitVal::Float(f) => TExpr::Double(f32::from_bits(f) as f64),
            LitVal::Double(d) => TExpr::Double(f64::from_bits(d)),
            _ => return te,
        };
        let node = match self.prog.expr(te) {
            TExpr::Int(_) | TExpr::Char(_) | TExpr::Long(_) | TExpr::Double(_) => {
                self.prog.exprs[te.idx()] = lit;
                te
            }
            TExpr::Block(stmts, res) => {
                let r = self.adapt_constant_node(res, v, class);
                self.prog.add(TExpr::Block(stmts, r))
            }
            _ if self.is_stable_path(te) => self.prog.add(lit),
            _ => {
                let stmts = self.prog.stmts.push_slice(&[TStmt::Expr(te)]);
                let l = self.prog.add(lit);
                self.prog.set_type(l, class);
                self.prog.add(TExpr::Block(stmts, l))
            }
        };
        self.prog.set_type(node, class);
        node
    }

    /// `Constant.convertTo`'s `classBound` (`core/Constants.scala` 152-164) of the target: a type variable its upper
    /// bound where that is a primitive class, else its lower bound's; an abstract type (a parameter, a member) its lower
    /// bound's; else itself (aliases already followed by the caller, `dealias`).
    fn constant_class_bound(&mut self, t: TypeId) -> TypeId {
        let mut seen: Vec<TypeId> = Vec::new();
        let mut t = t;
        // Each step a lower bound; a bound met again (variables bounding each other from below) ends the walk there.
        loop {
            let d = self.deref_alias(t);
            let d = self.strip_null(d);
            let d = self.canon_head(d);
            if seen.contains(&d) {
                return d;
            }
            seen.push(d);
            let next = match self.types.get(d) {
                Type::Var(v) => {
                    let info = &self.tvars[v];
                    let (upper, lower) = (info.upper.clone(), info.lower.clone());
                    if let Some(&u) = upper.iter().find(|&&u| self.is_numeric(u).is_some()) {
                        return u;
                    }
                    match lower.first() {
                        Some(&lo) => lo,
                        None => return d,
                    }
                }
                Type::Param(p) => {
                    let lo = self.syms.tparam(p).lower;
                    if self.canon(lo) == NOTHING || lo == ERROR { return d } else { lo }
                }
                Type::Member(..) | Type::Decl(_) => {
                    let (lo, _) = self.member_bounds(d);
                    if self.canon(lo) == NOTHING || lo == ERROR || lo == d { return d } else { lo }
                }
                _ => return d,
            };
            t = next;
        }
    }

    /// `stripNull` (`core/NullOpsDecorator.scala` 17-45): each step widened and dealiased (`widenDealias`); a union's
    /// sides stripped, the `Null` one dropped, else the union of them; an intersection rebuilt where both sides lost a
    /// `Null`; bounds both sides; the type itself where nothing was stripped (`tpStripped ne tpWiden`).
    fn strip_null(&mut self, t: TypeId) -> TypeId {
        let widened = self.widen_dealias(t);
        let stripped = match self.types.get(widened) {
            Type::Union(a, b, kind) => {
                let (x, y) = (self.strip_null(a), self.strip_null(b));
                if self.is_null_type(y) {
                    x
                } else if self.is_null_type(x) {
                    y
                } else if x == a && y == b {
                    widened
                } else {
                    self.types.union_as(kind, x, y)
                }
            }
            Type::Inter(a, b) => {
                let (x, y) = (self.strip_null(a), self.strip_null(b));
                if x != a && y != b { self.types.inter(x, y) } else { widened }
            }
            Type::BoundedWild(lo, hi) => {
                let (x, y) = (self.strip_null(lo), self.strip_null(hi));
                if x == lo && y == hi { widened } else { self.types.bounded_wild(x, y) }
            }
            _ => widened,
        };
        if stripped != widened { stripped } else { t }
    }

    /// `widenDealias` (`core/Types.scala` 1643-1648): `widen` (a path's, a literal's underlying type) then `dealias`,
    /// until neither changes the type.
    fn widen_dealias(&mut self, t: TypeId) -> TypeId {
        let mut t = t;
        loop {
            let w = self.widen_path(t);
            let w = self.widen_lit(w);
            let d = self.deref_alias(w);
            if d == t {
                return t;
            }
            t = d;
        }
    }

    /// `isNullType` (`core/Types.scala` 1870): `isRef(defn.NullClass)`.
    fn is_null_type(&mut self, t: TypeId) -> bool {
        let null = self.b.null;
        self.is_ref(t, super::check::RefSym::Class(null))
    }

    /// `Type.classSymbol` (`core/Types.scala` 629-659) as the lossy-conversion test reads it: a class's; a proxy's supertype's
    /// (a literal's class, a parameter's or an abstract member's bound, a path's widened type); of an intersection the
    /// side that derives from the other; of a union the side beside `Nothing`, else its join's, which is either side's
    /// class only where both have it (none otherwise: a final class like `Float` is no join of another).
    pub(super) fn class_symbol(&mut self, t: TypeId) -> Option<ClassId> {
        let t = self.deref_alias(t);
        match self.types.get(t) {
            Type::Class(c, _) | Type::Ctor(c) => Some(c),
            Type::Lit(_) => {
                let w = self.widen_lit(t);
                if w == t { None } else { self.class_symbol(w) }
            }
            Type::Term(_) | Type::Select(..) | Type::This(_) => {
                let w = self.widen_path(t);
                if w == t { None } else { self.class_symbol(w) }
            }
            Type::Param(p) => {
                let upper = self.syms.tparam(p).upper;
                if upper == t { None } else { self.class_symbol(upper) }
            }
            Type::Member(..) | Type::Decl(_) => {
                let (_, hi) = self.member_bounds(t);
                if hi == t || hi == ERROR { None } else { self.class_symbol(hi) }
            }
            Type::Annotated(u) | Type::Refined(u, _) | Type::Rec(u) | Type::Lambda(_, u) => self.class_symbol(u),
            // An open variable's `superType`: its `origin`'s, the parameter's `paramInfo`, its upper bound (`TVarExtra::
            // origin`, else the bounds the variable keeps of it, `declared`).
            Type::Var(v) => {
                let hi = match self.tvars[v].origin() {
                    Some(p) => self.syms.tparam(p).upper,
                    None => self.tvars[v].declared().1,
                };
                if hi == t { None } else { self.class_symbol(hi) }
            }
            // An application's `superType` (its constructor's bound applied, `kind_info`), an alias kept by name its
            // expansion, a match type its bound.
            Type::AppParam(..) | Type::AppMember(..) | Type::AppVar(..) => match self.applied_super_type(t) {
                Some(s) if s != t => self.class_symbol(s),
                _ => None,
            },
            Type::Alias(..) => match self.alias_kept_expansion(t) {
                Some(e) if e != t => self.class_symbol(e),
                _ => None,
            },
            Type::Match(_, m) => {
                let bound = self.types.match_info(m).bound;
                self.class_symbol(bound)
            }
            Type::Inter(a, b) => {
                let (x, y) = (self.class_symbol(a), self.class_symbol(b));
                match (x, y) {
                    (Some(l), Some(r)) if self.derives_from_with_value_classes(l, r) => Some(l),
                    (Some(l), Some(r)) if self.derives_from_with_value_classes(r, l) => Some(r),
                    _ => None,
                }
            }
            Type::Union(a, b, _) => {
                if self.deref_alias_canonical(a) == NOTHING {
                    return self.class_symbol(b);
                }
                if self.deref_alias_canonical(b) == NOTHING {
                    return self.class_symbol(a);
                }
                let (x, y) = (self.class_symbol(a), self.class_symbol(b));
                if x == y { x } else { None }
            }
            _ => None,
        }
    }

    /// `LossyWideningConstantConversion` (E167).
    #[cold]
    #[inline(never)]
    fn warn_lossy_constant(&mut self, from: &str, to: &str, span: Span) {
        let msg = format!("Widening conversion from {from} to {to} loses precision.\nWrite `.to{to}` instead.");
        self.warn_as(span, msg, crate::source::Warning::id(crate::warnings::id::LOSSY_WIDENING_CONSTANT_CONVERSION));
    }

    /// An `Int` constant `te` converted to the numeric class of `to` (`Constant.convertTo`, as `adapt` takes it): the
    /// `Long`, `Double` or `Float` constant of its value, E167 where the `Float` does not keep the `Int`. A builtin
    /// operator's constant right operand takes its left operand's class so (`prim_binop`); any other `te` is as it is.
    /// The numeric class `v` is pinned to: one of its lower bounds is that class and one of its upper bounds the same.
    fn pinned_numeric(&mut self, v: TVarId) -> Option<TypeId> {
        // Read in place, by index: a variable without bounds on both sides (most of those a literal meets) is pinned
        // by none, with nothing copied.
        if self.tvars[v].lower.is_empty() || self.tvars[v].upper.is_empty() {
            return None;
        }
        for i in 0..self.tvars[v].lower.len() {
            let l = self.deref_canonical(self.tvars[v].lower[i]);
            if self.is_numeric(l).is_none() {
                continue;
            }
            for j in 0..self.tvars[v].upper.len() {
                let u = self.deref_canonical(self.tvars[v].upper[j]);
                if self.same_type(l, u) {
                    return Some(l);
                }
            }
        }
        None
    }

    /// The source integer literal `e` is, through parentheses (`((0xffffffff))`): the literal's node.
    fn source_number(&self, e: ExprId) -> Option<ExprId> {
        match self.cur_ast().expr(e) {
            Expr::Number(_) => Some(e),
            Expr::Parens(inner) => self.source_number(inner),
            _ => None,
        }
    }

    pub(super) fn int_constant_as(&mut self, te: TExprId, ty: TypeId, to: TypeId, span: Span) -> (TExprId, TypeId) {
        let TExpr::Int(i) = self.prog.expr(te) else { return (te, ty) };
        let (made, made_ty) = self.int_constant_made(i, te, ty, to, span);
        if made == te {
            return (made, made_ty);
        }
        // The constant is a typed node as `type_expr` leaves one (its type, which a pickle's operator reads), and
        // stands where the literal it replaces stood (its span, which a pickle's positions read).
        self.prog.set_type(made, made_ty);
        if self.prog.records_spans() && self.prog.span_of(made).is_none() {
            if let Some((file, at)) = self.prog.span_of(te) {
                self.prog.set_span(made, file, at);
            }
        }
        (made, made_ty)
    }

    fn int_constant_made(&mut self, i: i32, te: TExprId, ty: TypeId, to: TypeId, span: Span) -> (TExprId, TypeId) {
        let v = i as i64;
        let to = self.deref_canonical(to);
        let target = match self.ref_target(to) {
            Some(super::check::RefSym::Class(c)) => c,
            _ => return (te, ty),
        };
        if target == self.b.long {
            return (self.prog.add(TExpr::Long(v)), self.literal_type(LitVal::Long(v)));
        }
        if target == self.b.double {
            return (self.prog.add(TExpr::Double(v as f64)), self.literal_type(LitVal::Double((v as f64).to_bits())));
        }
        if target == self.b.float {
            if (v as f32) as i64 != v {
                self.warn_lossy_constant("Int", "Float", span);
            }
            return (self.prog.add(TExpr::Double(v as f32 as f64)), self.literal_type(LitVal::Float((v as f32).to_bits())));
        }
        (te, ty)
    }

    fn literal_type(&mut self, value: LitVal) -> TypeId {
        if let Some(&t) = self.lit_types.get(&value) {
            return t;
        }
        let t = self.types.lit(value);
        self.lit_types.insert(value, t);
        t
    }

    pub fn literal_expr(&mut self, value: LitVal) -> TExprId {
        let e = match value {
            LitVal::Int(v) => TExpr::Int(v),
            LitVal::Byte(v) => TExpr::Int(v as i32),
            LitVal::Short(v) => TExpr::Int(v as i32),
            LitVal::Long(v) => TExpr::Long(v),
            LitVal::Double(bits) => TExpr::Double(f64::from_bits(bits)),
            // A `Float` is a `Double` node of its value typed `Float`.
            LitVal::Float(bits) => TExpr::Double(f32::from_bits(bits) as f64),
            LitVal::Char(c) => TExpr::Char(c),
            LitVal::Bool(b) => TExpr::Bool(b),
            LitVal::Str(s) => TExpr::Str(self.prog.add_str(self.interner.get(s))),
            // A class constant's tree is its `classOf[T]` (`Literal(Constant(T))`).
            LitVal::Class(class) => {
                let t = match self.types.get(class) {
                    Type::Class(_, args) => self.types.items(args).first().copied().unwrap_or(ANY),
                    _ => ANY,
                };
                return self.type_class_of(t, Span::default()).0;
            }
        };
        self.prog.add(e)
    }

    pub fn type_expr(&mut self, e: ExprId, expected: Option<TypeId>) -> (TExprId, TypeId) {
        // The rest of an item whose unit suspended is not typed (`Inlining::unwinding`), and a
        // completion that reaches its code is suspended with it, as the exception would leave it.
        if self.inlining.unwinding && self.unwinding_in(self.env.file) {
            self.inlining.typing_suspensions += 1;
            return (self.prog.add(TExpr::Unit), ERROR);
        }
        if let Some(exp) = expected {
            if let Some((ptys, ret)) = self.as_context_function(exp) {
                // A quote pattern's hole is typed against the context function type itself, as the reference exempts a
                // `SplicePattern` from the contextual closure (Typer 3909-3927): `$s` under a `Selector ?=> A => F`
                // binds an `Expr[Selector ?=> a => tpe]`.
                if !self.is_contextual_lambda(e) && !matches!(self.cur_ast().expr(e), ast::Expr::SplicePat(..)) {
                    return self.wrap_context_function(e, exp, &ptys, ret);
                }
            }
        }
        let vars_mark = self.tvars.len();
        let accessor_mark = self.accessor_pending.len();
        self.expr_depth += 1;
        let (te, ty) = self.type_expr_untracked(e, expected);
        // An error a lookup met while this was the innermost expression being typed takes its place
        // (`Worker::pending_places`).
        if !self.pending_places.is_empty() {
            self.place_pending(e);
        }
        self.expr_depth -= 1;
        // A protected method's reference whose call this tree did not make (`accessor_pending`) made none.
        if self.accessor_pending.len() > accessor_mark {
            self.accessor_pending.truncate(accessor_mark);
        }
        // The tree's interpolation (`Typer.simplify`): only where an inner one left a variable
        // of this tree's open, which most trees have none of, and not of a polymorphic method
        // named without a parameter list (`leave_vars_open`).
        if !self.open_vars.is_empty() {
            if self.open_vars.last().is_some_and(|&v| self.tvars.made_since(v, vars_mark)) && !self.unsimplified {
                self.interpolate_open(vars_mark, ty, expected);
            }
            self.unsimplified = false;
        } else if self.unsimplified {
            self.unsimplified = false;
        }
        // The reference the expression makes, checked where a deprecated definition was met
        // or the unused definitions' marks are kept (`deprecation::references_checked`).
        if super::deprecation::references_checked() {
            self.check_reference(e, te);
        }
        if self.index.is_some() {
            self.index_expr(e, te);
        }
        // A node handed back from elsewhere that another worker reads (the shared region's,
        // another worker's) is not changed under its readers: its copy takes the type.
        let typed = self.prog.typed(te, ty);
        if self.capturing() && typed != te {
            self.capture_forked_copy(te, typed);
        }
        let te = typed;
        if self.index.is_some() {
            self.index_node(e, te);
            if let Some(exp) = expected {
                self.index_expected(e, te, exp);
            }
        }
        if self.loaded.as_ref().map_or(false, |l| !l.replay_files.is_empty() && l.replay_files.contains_key(&self.env.file)) {
            self.replay_expr(e, te);
        }
        // A node handed back from elsewhere (an inline argument at its use) keeps its own source.
        if self.prog.records_spans() && self.prog.span_of(te).is_none() {
            let span = self.cur_ast().expr_span(e);
            self.prog.set_span(te, self.env.file, span);
            // A node of a body converted from a pickle: the tree it stands for, whose place the
            // pickle that holds an expansion of it writes.
            if self.capturing() {
                if let Some(r) = self.cur_ast().reader.as_deref() {
                    if let Some(addr) = r.places.whole(e) {
                        let file = r.places.file;
                        self.capture_tree(te, file, addr);
                    }
                }
            }
        } else if let Some(addr) = self.capturing().then(|| self.cur_ast().reader.as_deref().and_then(|r| r.places.whole_of_part(e).map(|a| (r.places.file, a)))).flatten() {
            // A node an enclosing tree of the pickle stands for whole (the block of an anonymous
            // class, typed as its instance), which the place of the tree is.
            self.capture_tree(te, addr.0, addr.1);
        } else if self.capturing() && self.inline.depth > 0 && matches!(self.cur_ast().expr(e), Expr::Splice(_)) && self.prog.expr(te).is_constant() {
            // A macro's constant in the place of its splice: the splice's place, where scalac's
            // folding of the expansion's `INLINED` leaves the literal. Any other tree keeps its
            // quote's.
            let span = self.cur_ast().expr_span(e);
            self.prog.set_span(te, self.env.file, span);
            if let Some(r) = self.cur_ast().reader.as_deref() {
                if let Some(&addr) = r.places.exprs.get(e.idx()) {
                    let file = r.places.file;
                    self.capture_tree(te, file, addr);
                }
            }
        }
        (te, ty)
    }

    /// Records of a product's node what its producer's typing recorded of the expansion it
    /// stands in (kind 8 version 2): the expansion with its method, a leaf, a
    /// type test of the call's type arguments.
    #[cold]
    #[inline(never)]
    fn replay_expr(&mut self, e: ExprId, te: TExprId) {
        let Some(r) = self.cur_ast().reader.as_deref() else { return };
        let (callee, leaf, test) = (r.replay.expansions.get(&e).copied(), r.replay.leaves.contains_key(&e), r.replay.test_exprs.contains_key(&e));
        if leaf {
            self.mark_leaf(te);
        }
        if let Some(callee) = callee {
            self.prog.note_expansion(te, crate::tir::Expansion { callee, replaced: crate::ast::ListRef::EMPTY });
        }
        if let (true, TExpr::TypeTest(_, t, _)) = (test, self.prog.expr(te)) {
            self.prog.leaf_tests.insert(t, ());
        }
    }

    /// A chain of `+` goes on in its head through parentheses, a block, an interpolation, a
    /// splice, an inline parameter, a transparent inline method's call and the branch that a
    /// folded condition leaves, as scalac's backend finds it; behind anything else the source
    /// had around the head it ends. Where the typer writes such an expression as the node
    /// inside it (an ascription, a cast, a `toString` of a string, `synchronized`), the node
    /// says so, whatever it is when it is marked: a hole is filled and a call in a quote
    /// expanded later. Only a `String` heads a chain.
    pub(super) fn end_chain(&mut self, te: TExprId, ty: TypeId) {
        // Outside a quote a node stays what it is, and only these three carry a chain on. A
        // stored inline body is filled as a quote is: a parameter's node takes the mark for the
        // argument that stands for it (`substitution.rs`).
        let filled = self.quote.level > 0 || self.checks_inline_definition();
        let carries = filled || matches!(self.prog.expr(te), TExpr::StrConcat(_) | TExpr::Block(..) | TExpr::If(..));
        if carries && self.is_string(ty) {
            self.prog.mark_chain_end(te);
        }
    }

    pub fn is_string(&mut self, ty: TypeId) -> bool {
        self.stands_for(ty, self.b.t_string)
    }

    /// Whether `ty` is the class type `of` or an alias of it. A class that is no opaque type
    /// is itself, which keeps `dealias` off the types that most expansions and conditions have.
    fn stands_for(&mut self, ty: TypeId, of: TypeId) -> bool {
        if ty == of {
            return true;
        }
        let t = self.deref_canonical(ty);
        match self.types.get(t) {
            Type::Class(c, _) => t == of || (self.syms.class(c).kind == ClassKind::Opaque && self.dealias_canonical(t) == of),
            _ => self.dealias_canonical(t) == of,
        }
    }

    /// An ascription ends a chain of `+` and, to a type that is no literal type, keeps the
    /// condition it is from being a constant.
    fn ascribed(&mut self, te: TExprId, ty: TypeId) {
        self.end_chain(te, ty);
        // `(this: A)` is no longer the class's `this.type` (an inline call on it binds a proxy, `Inliner.canElideThis`),
        // the local standing for `this` in a lambda's class for a SAM type alike.
        if self.is_this_node(te) && !matches!(self.types.get(ty), Type::This(_)) {
            *self.expr_marks.entry(te).or_default() |= super::MARK_RETYPED;
        }
        if self.stands_for(ty, self.b.t_boolean) && self.fold_type(ty).is_none() {
            *self.expr_marks.entry(te).or_default() |= super::MARK_ASCRIBED;
        }
    }

    /// The branch that a folded condition leaves stands for its `if`, of type `ty`.
    pub fn mark_taken_branch(&mut self, cond: TExprId, te: TExprId, ty: TypeId) {
        if !self.is_string(ty) || !matches!(self.prog.expr(te), TExpr::If(..)) {
            return;
        }
        // A plain call still pending folds by its type alone, as scalac's typer leaves it: a
        // constant type (`inline def yes: true`), not a `Boolean` its expansion would be.
        // One that holds a pending call is folded once the call is expanded, as scalac folds it
        // after its `Inlining` phase (`fold_conditions_later`).
        let folded = if let Some(t) = self.pending_type(cond) {
            match self.fold_type(t) {
                Some(LitVal::Bool(b)) => Some(b),
                _ => None,
            }
        } else if self.holds_pending_call(cond) {
            self.attempts.fold_later.push((cond, te));
            None
        } else {
            self.folded_condition(cond)
        };
        if let Some(first) = folded {
            self.prog.mark_taken(te, first);
        }
    }

    /// The value of a condition that scalac folds away (`FirstTransform.transformIf` after
    /// `constToLiteral` and `ConstFold`, probed on 3.8.4): a constant whose evaluation is pure,
    /// so that nothing is lost with it.
    ///
    /// A constant is a literal, `null`, a `final val` without a type or an `inline val` reached
    /// by a stable path (`this`, a `val`, a `lazy val`, an object, a field of those; the path is
    /// not evaluated, so nothing on it is initialised), an operator over constants (`1 < 2`,
    /// `null == null`, `!false`, `("a" + "b") == "ab"`), `!`, `&`, `|` and `^` over conditions
    /// that are constants (`(if true then true else false) | false`), `true || x` and
    /// `false && x` whatever `x` is (where `true | x` evaluates `x`), an `if` on a constant
    /// whose branch is one, and a block of pure bindings (a constant `val`, a `def`) around
    /// one. It is no constant behind a `var`, a `def` or `new`, nor with a statement in front
    /// of it, nor where a cast or a `toString` was written
    /// (`true.asInstanceOf[Boolean]`, `"a".toString == "a"`), which the typer erased and marked
    /// (`MARK_CALL`). An ascription to a type that is no literal type (`(true: Boolean)`,
    /// `MARK_ASCRIBED`) keeps the condition it is from being a constant, while an operation
    /// over it sees the constant (`(true: Boolean) == true`, `!(false: Boolean)`), as scalac's
    /// `ConstantTree` looks through a `Typed`. The typer writes a constant member as its
    /// literal behind a stable path and keeps the selection behind any other receiver.
    pub fn folded_condition(&mut self, cond: TExprId) -> Option<bool> {
        if self.expr_marks.get(&cond).map_or(false, |&m| m & super::MARK_ASCRIBED != 0) {
            return None;
        }
        self.fold_pure_bool(cond)
    }

    fn fold_pure_bool(&mut self, e: TExprId) -> Option<bool> {
        match self.prog.expr(e) {
            TExpr::Bool(v) if !self.written_as_call(e) => Some(v),
            TExpr::Block(stmts, res) => {
                if !self.pure_bindings(stmts) {
                    return None;
                }
                self.fold_pure_bool(res)
            }
            TExpr::If(c, a, Some(b)) => {
                let branch = if self.fold_pure_bool(c)? { a } else { b };
                self.fold_pure_bool(branch)
            }
            TExpr::Unary(UnOp::BoolNot, a) => self.fold_pure_bool(a).map(|v| !v),
            TExpr::Prim(PrimOp::BoolOr, a, b) => match self.fold_pure_bool(a)? {
                true => Some(true),
                false => self.fold_pure_bool(b),
            },
            TExpr::Prim(PrimOp::BoolAnd, a, b) => match self.fold_pure_bool(a)? {
                true => self.fold_pure_bool(b),
                false => Some(false),
            },
            TExpr::Prim(op @ (PrimOp::BoolStrictAnd | PrimOp::BoolStrictOr | PrimOp::BoolXor), a, b) => {
                let (x, y) = (self.fold_pure_bool(a)?, self.fold_pure_bool(b)?);
                Some(match op {
                    PrimOp::BoolStrictAnd => x & y,
                    PrimOp::BoolStrictOr => x | y,
                    _ => x ^ y,
                })
            }
            TExpr::Prim(..) | TExpr::Unary(..) | TExpr::Local(_) | TExpr::Static(_) | TExpr::Field(..) if self.is_pure_constant(e) => {
                match (self.fold_constant_as_typed(e), self.prog.expr(e)) {
                    (Some(LitVal::Bool(v)), _) => Some(v),
                    // A top-level `final val`, which a reference names where a member's is
                    // written as its literal.
                    (None, TExpr::Static(s)) => match self.constant_value(s) {
                        Some(TExpr::Bool(v)) => Some(v),
                        _ => None,
                    },
                    _ => None,
                }
            }
            _ => None,
        }
    }

    /// Statements that scalac's constant folder sees through: a `def`, and a `val` bound to a
    /// constant.
    fn pure_bindings(&mut self, stmts: ListRef) -> bool {
        let items: Vec<TStmt> = self.prog.stmts[stmts.range()].to_vec();
        items.into_iter().all(|st| match st {
            TStmt::Fun(_) => true,
            TStmt::Val(s, init) => {
                let info = self.syms.sym(s);
                info.kind == SymKind::Val && info.mods & mods::LAZY == 0 && self.is_pure_constant(init) && self.fold_constant_as_typed(init).is_some()
            }
            TStmt::Expr(_) | TStmt::Pat(..) => false,
        })
    }

    fn written_as_call(&self, e: TExprId) -> bool {
        self.expr_marks.get(&e).map_or(false, |&m| m & super::MARK_CALL != 0)
    }

    fn is_pure_constant(&self, e: TExprId) -> bool {
        if self.written_as_call(e) {
            return false;
        }
        match self.prog.expr(e) {
            TExpr::Int(_) | TExpr::Long(_) | TExpr::Double(_) | TExpr::Bool(_) | TExpr::Char(_) | TExpr::Str(_) | TExpr::Null => true,
            TExpr::Local(_) | TExpr::Static(_) | TExpr::Field(..) => self.is_stable_path(e),
            TExpr::Unary(_, a) => self.is_pure_constant(a),
            TExpr::Prim(_, a, b) => self.is_pure_constant(a) && self.is_pure_constant(b),
            TExpr::StrConcat(l) => self.prog.expr_list(l).iter().all(|&i| self.is_pure_constant(i)),
            TExpr::Block(stmts, res) => stmts.is_empty() && self.is_pure_constant(res),
            _ => false,
        }
    }

    /// A path scalac takes for stable: no `var`, no by-name parameter and no call on the way.
    pub(super) fn is_stable_path(&self, e: TExprId) -> bool {
        let stable = |s: SymId| {
            let info = self.syms.sym(s);
            info.kind != SymKind::Var && !info.by_name
        };
        match self.prog.expr(e) {
            TExpr::Module(_) | TExpr::This | TExpr::Super(_) => true,
            TExpr::Local(s) | TExpr::Static(s) => stable(s),
            TExpr::Field(recv, s) => stable(s) && self.is_stable_path(recv),
            _ => false,
        }
    }

    /// `x ?=> body`, a context function literal, which is typed against the context function
    /// type expected of it rather than wrapped in one.
    fn is_contextual_lambda(&self, e: ExprId) -> bool {
        let ast = self.cur_ast();
        match ast.expr(e) {
            Expr::Lambda(params, _) => !params.is_empty() && ast.lambda_params[params.range()].iter().all(|p| p.contextual),
            Expr::Parens(inner) => self.is_contextual_lambda(inner),
            _ => false,
        }
    }

    /// An expression where `A ?=> B` is expected becomes `(using contextual$1: A) => e`, with
    /// the parameter a given while `e` is typed against `B`, as in Scala.
    fn wrap_context_function(&mut self, e: ExprId, expected: TypeId, ptys: &[TypeId], ret: TypeId) -> (TExprId, TypeId) {
        let span = self.cur_ast().expr_span(e);
        self.check_curried_dependent(expected, span);
        self.push_scope();
        let mut syms = Vec::with_capacity(ptys.len());
        // A parameter whose type holds a wildcard (a default getter's prototype, `wildApprox` of
        // `T ?=> Int`) is given none: its type is inferred from the body, as
        // `Typer.makeContextualFunction` gives such a parameter an empty `TypeTree` (`pos/i7778b`).
        let has_wild = ptys.iter().any(|&t| self.mentions_proto_var(t));
        let ptys: Vec<TypeId> = if has_wild { ptys.iter().map(|_| self.fresh_var()).collect() } else { ptys.to_vec() };
        let ptys = &ptys[..];
        for (i, &t) in ptys.iter().enumerate() {
            let sym = self.indexed_local("contextual", i as u32 + 1, t, span);
            self.bind_given(sym);
            syms.push(sym);
        }
        let ret = self.context_result(expected, &syms, ret);
        let ret = self.concrete_expected(Some(ret)).unwrap_or(ret);
        let body = self.check_expr(e, ret);
        self.pop_scope();
        let ty = self.closure_type(true, &syms, ptys, ret, span);
        let l = self.prog.syms(&syms);
        let te = self.prog.add(TExpr::Lambda(l, body));
        self.prog.set_type(te, ty);
        if self.prog.records_spans() && self.prog.span_of(te).is_none() {
            self.prog.set_span(te, self.env.file, span);
        }
        (te, ty)
    }

    /// An integer literal typed by its expected type (`typedNumber`), out of line: the match of
    /// `type_expr_untracked` stays as small for every other expression.
    #[inline(never)]
    fn type_integer_literal(&mut self, lit: Expr, expected: Option<TypeId>, span: Span) -> (TExprId, TypeId) {
        let ast = self.cur_ast();
        // `typedNumber`'s `pt.dealias.isRef(..)` of a primitive numeric class (`is_ref`: an alias kept by name,
        // a refinement, an annotation read through): a union is none (its numeric alternative is
        // `adaptToSubType`'s `convertTo` to the union, or the view's), a variable its upper bound where that is a
        // primitive class (`classBound`'s constraint entry, `hi.classSymbol`).
        let mut exp = expected.map(|t| self.deref_canonical(t));
        // A variable expected (a type parameter's formal, `Tuple2.apply`'s, `List.apply`'s) is no class to
        // `isRef`: the digits are an `Int`'s, the constant converted below to the bound's class.
        let mut from_var = false;
        match exp.map(|t| self.types.get(t)) {
            // A variable the constraint pins (the same numeric class above and below it: an invariant
            // `T` of a `C[T]` expected as `C[Long]`) is that instance (`TypeVar.instanceOpt` under `dealias`),
            // whose class `isRef` asks.
            Some(Type::Var(var)) => match self.pinned_numeric(var) {
                Some(pinned) => exp = Some(pinned),
                None => {
                    exp = self.numeric_upper_bound(var, false);
                    from_var = true;
                }
            },
            Some(Type::Union(..)) => exp = None,
            _ => {}
        }
        // The class each `isRef` asks of the target, its walk taken once (`ref_target`).
        let target = match exp.and_then(|t| self.ref_target(t)) {
            Some(super::check::RefSym::Class(c)) => Some(c),
            _ => None,
        };
        // An integer literal of the source is read from its digits by the class expected, as `typedNumber`
        // reads them (`FromDigits`, its error at the literal and the number 0): a `Long`'s by
        // `longFromDigits`; a `Float`'s or a `Double`'s, but for hexadecimal digits, as a floating number (a
        // binary literal's digits as decimal ones); any other's by `intFromDigits`, whose `Int` the
        // constant conversions below then take to the class expected (hexadecimal digits widened to a
        // `Float` or `Double` among them). A constant made without source text is its value.
        let v = match lit {
            Expr::Number(n) => {
                let num = ast.number(n);
                let radix = num.radix as i64;
                // A decimal literal of at most `Int.MaxValue` reads alike by `intFromDigits` and
                // `longFromDigits`: its value, which the parser's carrier holds, with no text read again.
                let small = crate::digits::small_decimal(num);
                if !from_var && target == Some(self.b.long) {
                    let v = match small {
                        Some(v) => v,
                        None => {
                            let (digits, radix) = self.number_digits(num);
                            crate::digits::long_from_digits(&digits, radix).unwrap_or_else(|err| {
                                self.error(span, err.message());
                                0
                            })
                        }
                    };
                    return (self.prog.add(TExpr::Long(v)), self.literal_type(LitVal::Long(v)));
                }
                if !from_var && radix != 16 && (target == Some(self.b.float) || target == Some(self.b.double)) {
                    let (digits, _) = self.number_digits(num);
                    let nonzero = digits.bytes().any(|c| matches!(c, b'1'..=b'9'));
                    if target == Some(self.b.float) {
                        let f = digits.parse::<f32>().unwrap_or(0.0);
                        self.number_range(f.is_infinite(), f == 0.0 && nonzero, span);
                        // E167 where the digits are an `Int` the `Float` does not keep.
                        if digits.parse::<i32>().is_ok_and(|i| f as i32 != i) {
                            self.warn_lossy_constant("Int", "Float", span);
                        }
                        return (self.prog.add(TExpr::Double(f as f64)), self.literal_type(LitVal::Float(f.to_bits())));
                    }
                    let d = digits.parse::<f64>().unwrap_or(0.0);
                    self.number_range(d.is_infinite(), d == 0.0 && nonzero, span);
                    return (self.prog.add(TExpr::Double(d)), self.literal_type(LitVal::Double(d.to_bits())));
                }
                match small {
                    Some(v) => v,
                    None => {
                        let (digits, radix) = self.number_digits(num);
                        match crate::digits::int_from_digits(&digits, radix) {
                            Ok(i) => i as i64,
                            Err(err) => {
                                self.error(span, err.message());
                                0
                            }
                        }
                    }
                }
            }
            Expr::IntLit(v) => v,
            _ => unreachable!(),
        };
        // The constant converted to the numeric class expected, a constant of that class
        // (`Constant.convertTo` in `adapt`): `1` where a `Long` is expected is a `1L`.
        if target == Some(self.b.long) {
            return (self.prog.add(TExpr::Long(v)), self.literal_type(LitVal::Long(v)));
        }
        if target == Some(self.b.double) {
            return (self.prog.add(TExpr::Double(v as f64)), self.literal_type(LitVal::Double((v as f64).to_bits())));
        }
        if target == Some(self.b.float) {
            // `typedNumber`'s `floatFromDigits`, E167 where the digits are an `Int` the `Float` does not keep.
            if i32::try_from(v).is_ok_and(|i| (v as f32) as i32 != i) {
                self.warn_lossy_constant("Int", "Float", span);
            }
            return (self.prog.add(TExpr::Double(v as f32 as f64)), self.literal_type(LitVal::Float((v as f32).to_bits())));
        }
        // An integer literal narrows to the Byte or Short that is expected when it fits.
        let narrow = if exp == Some(self.b.t_byte) && (i8::MIN as i64..=i8::MAX as i64).contains(&v) {
            Some(self.b.t_byte)
        } else if exp == Some(self.b.t_short) && (i16::MIN as i64..=i16::MAX as i64).contains(&v) {
            Some(self.b.t_short)
        } else {
            None
        };
        if let Some(t) = narrow {
            return (self.prog.add(TExpr::Int(v as i32)), t);
        }
        if v < i32::MIN as i64 || v > i32::MAX as i64 {
            self.error(span, "number too large for Int; use an L suffix for Long");
        }
        let ty = self.literal_type(LitVal::Int(v as i32));
        (self.prog.add(TExpr::Int(v as i32)), ty)
    }

    fn type_expr_untracked(&mut self, e: ExprId, expected: Option<TypeId>) -> (TExprId, TypeId) {
        let ast = self.cur_ast();
        let span = ast.expr_span(e);
        match ast.expr(e) {
            lit @ (Expr::IntLit(_) | Expr::Number(_)) => self.type_integer_literal(lit, expected, span),
            Expr::LongLit(v) => {
                let ty = self.literal_type(LitVal::Long(v));
                (self.prog.add(TExpr::Long(v)), ty)
            }
            Expr::DoubleLit(v) => {
                let ty = self.literal_type(LitVal::Double(v.to_bits()));
                (self.prog.add(TExpr::Double(v)), ty)
            }
            Expr::DecimalLit(s) => {
                // dotty's `Typer.typedNumber`: where a `Float` is expected the digits are read as
                // one (`FromDigits.floatFromDigits`), not as the `Double` rounded again; anywhere
                // else as a `Double` (`doubleFromDigits`). Out of the type's range the literal is
                // "number too large", or "number too small" when nonzero digits read as zero.
                let digits = ast.str(s);
                // Whether the digits are a zero's, read only of a value that is zero.
                let nonzero = || !digits.bytes().take_while(|&c| c != b'e' && c != b'E').all(|c| matches!(c, b'0' | b'.' | b'-' | b'+'));
                // `typedNumber`'s `target.isRef(defn.FloatClass)`.
                let float_class = self.b.float;
                let float = expected.is_some_and(|t| self.is_ref(t, super::check::RefSym::Class(float_class)));
                let (v, ty) = if float {
                    let v = digits.parse::<f32>().unwrap_or(0.0);
                    self.number_range(v.is_infinite(), v == 0.0 && nonzero(), span);
                    (v as f64, self.literal_type(LitVal::Float(v.to_bits())))
                } else {
                    let v = digits.parse::<f64>().unwrap_or(0.0);
                    self.number_range(v.is_infinite(), v == 0.0 && nonzero(), span);
                    (v, self.literal_type(LitVal::Double(v.to_bits())))
                };
                (self.prog.add(TExpr::Double(v)), ty)
            }
            Expr::FloatLit(v) => (self.prog.add(TExpr::Double(v as f64)), self.literal_type(LitVal::Float(v.to_bits()))),
            Expr::BoolLit(v) => {
                let ty = self.literal_type(LitVal::Bool(v));
                (self.prog.add(TExpr::Bool(v)), ty)
            }
            Expr::CharLit(v) => {
                let ty = self.literal_type(LitVal::Char(v as u16));
                (self.prog.add(TExpr::Char(v as u16)), ty)
            }
            Expr::StringLit(s) => {
                let r = self.prog.add_str(ast.str(s));
                let name = self.interner.intern(ast.str(s));
                let ty = self.literal_type(LitVal::Str(name));
                (self.prog.add(TExpr::Str(r)), ty)
            }
            Expr::UnitLit => (self.prog.add(TExpr::Unit), self.b.t_unit),
            Expr::Ident(_) | Expr::SymRef(_) | Expr::Select(..) | Expr::Apply(..) | Expr::UsingApply(..)
            | Expr::TypeApply(..) => {
                let part = self.body_part(super::profile::Part::Apply);
                let typed = self.type_application(e, expected);
                self.part_end(part);
                typed
            }
            Expr::This => match self.this_class() {
                Some(c) if self.parent_args_of == Some(c) => {
                    self.error(span, "this can be used only in a class, object, or template");
                    (self.prog.add(TExpr::Unit), ERROR)
                }
                Some(c) => {
                    self.complete_class(c);
                    if let Some((proxy, ty)) = self.inline_this(c) {
                        let te = match proxy {
                            Some(p) => match self.inline_arg(p) {
                                Some((receiver, _)) => receiver,
                                None => self.prog.add(TExpr::Local(p)),
                            },
                            None if self.syms.class(c).kind == ClassKind::Object => self.prog.add(TExpr::Module(c)),
                            None => self.prog.add(TExpr::This),
                        };
                        return (te, ty);
                    }
                    // `this` is the one value of `this.type`.
                    let ty = match expected.map(|e| (e, self.types.get(e))) {
                        Some((e, Type::This(k))) if k == c => e,
                        _ => self.syms.this_type(c),
                    };
                    (self.this_ref(c), ty)
                }
                None => {
                    // A top-level class's parent's argument has no class around it: scalac's words there.
                    let msg = if self.env.frames.iter().any(|f| matches!(f, Frame::Ctor(_))) {
                        "this can be used only in a class, object, or template"
                    } else {
                        "'this' is not available outside of a class"
                    };
                    self.error(span, msg);
                    (self.prog.add(TExpr::Unit), ERROR)
                }
            },
            Expr::ThisOf(t) => {
                let ty = self.resolve_type(t);
                match self.class_of(ty) {
                    Some(c) if self.syms.class(c).kind == ClassKind::Object && !self.env.frames.iter().any(|f| matches!(f, Frame::Class(k) if *k == c)) => {
                        (self.prog.add(TExpr::Module(c)), ty)
                    }
                    Some(c) => self.type_this_of(c),
                    None => (self.prog.add(TExpr::Unit), ERROR),
                }
            }
            Expr::QualThis(name) => match self.qualified_this_class(name).filter(|&c| self.parent_args_of != Some(c)) {
                Some(c) => {
                    self.complete_class(c);
                    self.type_this_of(c)
                }
                None => {
                    let msg = format!("{} is not an enclosing class", self.name_str(name));
                    self.error(span, msg);
                    (self.prog.add(TExpr::Unit), ERROR)
                }
            },
            Expr::ClassOf(t) => {
                let ty = self.resolve_type(t);
                let (te, class) = self.type_class_of(ty, span);
                (te, self.class_constant_type(class))
            }
            Expr::Unsupported(what) => {
                let msg = format!("not supported yet: {}", self.cur_ast().strings[what.idx()]);
                self.error_by(crate::source::Group::Own, span, msg);
                (self.prog.add(TExpr::Unit), ERROR)
            }
            Expr::Withheld(msg) => {
                let msg = self.cur_ast().strings[msg.idx()].clone();
                // Which worker meets a withheld body depends on which typed it (`withheld_met`'s
                // readers, the lenient retry and a run's halt): on a fork, one worker types the build.
                self.told_once("a withheld body met");
                self.error_by(crate::source::Group::Own, span, msg);
                self.withheld_met += 1;
                let note = self.diags.items.last().cloned();
                // What a run that reaches it stops at, in this interpreter or a later one that
                // reuses the typed body (a second macro expansion).
                let template = self.prog.add_str(WITHHELD_TEMPLATE);
                let none = self.prog.list(&[]);
                let te = self.prog.add(TExpr::Js(template, none));
                if let Some(d) = note {
                    self.withheld_notes.insert(te, d);
                }
                (te, ERROR)
            }
            Expr::Super(qual, _) => {
                if qual == names::EMPTY || self.super_qualifying_class(qual, span).is_some() {
                    self.error_by(crate::source::Group::Parser, span, "super can only be used to select a member");
                }
                (self.prog.add(TExpr::Unit), ERROR)
            }
            Expr::NamedArg(_, v) => {
                self.error_by(crate::source::Group::Own, span, "named arguments are only allowed in argument lists");
                self.type_expr(v, expected)
            }
            Expr::Quote(body) => self.type_quote(body, span, expected),
            Expr::QuoteType(t) => self.type_quote_type(t, span),
            Expr::Splice(inner) => self.type_splice(inner, span, expected),
            Expr::SplicePat(p) => self.type_pattern_hole(p, span, expected),
            Expr::Infix(l, op, r, op_end) => {
                let part = self.body_part(super::profile::Part::Apply);
                let typed = match ast.reader.as_deref() {
                    Some(_) => self.type_infix_placed(e, l, op, r, span, expected),
                    None => self.type_infix(l, op, r, op_end, span, expected),
                };
                self.part_end(part);
                typed
            }
            Expr::Prefix(op, operand) => self.type_prefix(op, operand, span),
            Expr::AsFunction(qual) => self.type_as_function(qual, span, expected),
            Expr::Lambda(params, body) => {
                let part = self.body_part(super::profile::Part::Closure);
                self.sites.owners.push(SiteOwner::Lambda(span));
                let pending = self.attempts.pending_len();
                let typed = self.type_lambda(params, body, span, expected);
                self.sites.owners.pop();
                if self.attempts.pending_len() > pending {
                    self.deferred_lambdas.insert((self.env.file.0, span.start, span.end), typed.0);
                }
                self.part_end(part);
                typed
            }
            Expr::PolyLambda(tparams, lambda) => self.type_poly_lambda(e, tparams, lambda, span, expected),
            Expr::If(c, t, els) => self.type_plain_if(c, t, els, expected),
            Expr::InlineIf(c, t, els) => self.type_inline_if(c, t, els, span, expected),
            Expr::InlineMatch(scrut, cases) => self.type_inline_match(scrut, cases, span, expected),
            Expr::While(c, body) => {
                let tc = self.check_expr(c, self.b.t_boolean);
                let (tb, _) = self.type_expr(body, None);
                (self.prog.add(TExpr::While(tc, tb)), self.b.t_unit)
            }
            Expr::Block(stmts) => self.type_block(stmts, expected, Some(span)),
            Expr::Match(scrut, cases) => self.type_match(scrut, cases, span, expected),
            Expr::For(enums, body, is_yield) => {
                let rest = ForRest::Rest { idx: enums.start, end: enums.start + enums.len, body, is_yield };
                self.type_for(rest, span, expected)
            }
            Expr::Assign(lhs, rhs) => self.type_assign(lhs, rhs, span),
            Expr::Tuple(elems) => self.type_tuple(ast.expr_list(elems), expected),
            Expr::NamedTuple(names, values) => self.type_named_tuple(names, values, expected, span),
            Expr::Parens(inner) => {
                // `typedParens`'s `checkDeprecatedAssignmentSyntax` of `Parens(Assign(..))`.
                if !ast.notes.assignment_tuples.is_empty() {
                    self.check_assignment_syntax(e);
                }
                let typed = self.type_expr(inner, expected);
                if self.denotation_marks.is_some() {
                    self.mark_block_node(inner, typed.0);
                }
                typed
            }
            Expr::Unchecked(inner) => {
                let (te, ty) = self.type_expr(inner, expected);
                if self.denotation_marks.is_some() {
                    self.mark_block_node(inner, te);
                }
                *self.expr_marks.entry(te).or_default() |= super::MARK_UNCHECKED;
                if self.capturing() {
                    self.capture_wrap(te, Wrap::Unchecked);
                }
                self.end_chain(te, ty);
                (te, ty)
            }
            // The elements of a repeated parameter's argument, as the call's typing makes them.
            Expr::SeqLit(l, elem) => {
                let elem = self.resolve_type(elem);
                let items: Vec<TExprId> = ast.expr_list(l).to_vec().into_iter().map(|a| self.check_expr(a, elem)).collect();
                let l = self.prog.list(&items);
                let seq = self.prog.add(TExpr::SeqLit(l));
                if self.capturing() {
                    self.capture_form(seq, crate::tir::capture::Form::Repeated(elem));
                }
                let ty = match self.seq_class() {
                    Some(seq_class) => self.applied_class(seq_class, &[elem]),
                    None => ERROR,
                };
                self.prog.set_type(seq, ty);
                (seq, ty)
            }
            Expr::Typed(inner, ty) => {
                if matches!(ast.ty(ty), TyExpr::Repeated(_)) {
                    // Where a library body reads a repeated parameter as a value (`m.attrs` of a
                    // `val attrs: Attr*`), scalac ascribes the read with the repeated type: the
                    // sequence.
                    if !self.is_body_file(self.env.file) {
                        self.error_by(crate::source::Group::Parser, span, "a vararg splice is only allowed as the last argument");
                    }
                    // An array spread as it is written (`f(arr*)`): the sequence a conversion
                    // makes of it is the typer's, which a Java parameter takes as the array.
                    let (te, ty) = self.type_expr(inner, expected);
                    if self.denotation_marks.is_some() {
                        self.mark_block_node(inner, te);
                    }
                    if self.array_element(ty).is_some() {
                        self.prog.mark_spread(te);
                    }
                    return (te, ty);
                }
                // `e: @A` (dotty's `Annotated` tree of `e`): the type `e` was assigned, annotated
                // where `A` resolves to `RuntimeChecked` (`Typer.typedAnnotated`'s
                // `arg1.tpe.widenIfUnstable`, Typer.scala 3667-3671): a stable reference's
                // `TermRef`, an ascription's written type (`((a: Option[Int])): @A` is
                // `Option[Int] @A`), any other expression's own type; `e`'s own else. `e: T @A` is an
                // ascription below, of the type the resolver gives `T @A`.
                if matches!(ast.ty(ty), TyExpr::Annotated(..)) {
                    let (inner_ty, classes) = ast.annotations_of(ty);
                    if matches!(ast.ty(inner_ty), TyExpr::Wildcard) {
                        let real = classes.into_iter().any(|class| self.runtime_checked_annot(class));
                        let (te, tty) = self.type_expr(inner, expected);
                        if self.denotation_marks.is_some() {
                            self.mark_block_node(inner, te);
                        }
                        if real && tty != ERROR {
                            let own = if self.selector_is_reference(inner, te) { self.path_of(te).unwrap_or(tty) } else { tty };
                            return (te, self.types.mk(Type::Annotated(own)));
                        }
                        return (te, tty);
                    }
                }
                let t = self.resolve_type(ty);
                // An ascription scalac inserted in a library body yields to the expression's own
                // type as a val's inferred type does.
                if self.in_converted_body() && ast.inferred_types.binary_search(&ty.0).is_ok() {
                    let typed = self.type_inferred_val(inner, t);
                    self.ascribed(typed.0, typed.1);
                    return typed;
                }
                // The inner tree's own type, with its instantiated type arguments (`ConstFold.ConstantTree` reads it
                // through the `Typed`).
                let (te, own_ty) = self.check_expr_adapted(inner, t);
                if self.denotation_marks.is_some() {
                    self.mark_block_node(inner, te);
                }
                if matches!(self.prog.expr(te), TExpr::Lambda(..)) && self.as_context_function(t).is_some() {
                    *self.expr_marks.entry(te).or_default() |= super::MARK_ASCRIBED_CLOSURE;
                }
                // A value widened to a `Double` has no node of its own (`(i + 1).toDouble` is the
                // addition with `Double` recorded), so its ascription to a reference type stands
                // in a block of its own rather than record its type over the widened one; a
                // quote's tree keeps the ascription's shape for the macros that read it.
                // A literal narrowed to the `Byte`, `Short`, `Char` or `Float` expected is the same
                // node with that type recorded, which its ascription to a reference type would record
                // over, boxing it as the literal's own class: the block keeps the narrow type.
                let narrowed_literal = matches!(self.prog.expr(te), TExpr::Int(_) | TExpr::Double(_))
                    && self.prog.type_of(te).map(|it| self.canon(it)).map_or(false, |it| [self.b.t_byte, self.b.t_short, self.b.t_char, self.b.t_float].contains(&it) && !self.same_type(it, t));
                // A plain call still pending, whose node its expansion takes later, keeps the type
                // the typing gave it (a widening) under the ascription's.
                let pending_call = self.prog.type_of(te).map_or(false, |it| !self.same_type(it, t) && self.is_numeric(it).is_some()) && self.is_pending_call(te);
                let node = match self.prog.type_of(te) {
                    Some(inner_ty) if (self.canon(inner_ty) == self.b.t_double || narrowed_literal || pending_call) && self.is_numeric(t).is_none() && self.quote.level == 0 => {
                        let node = self.prog.add(TExpr::Block(crate::ast::ListRef::EMPTY, te));
                        if self.denotation_marks.is_some() {
                            self.mark_wrapper(node, te);
                        }
                        node
                    }
                    _ => te,
                };
                // `Typed(expr, _)`'s `expr` as `ConstantTree` reads it, before the ascription marks the node: its own
                // typed type, `null` included, kept by the node the ascription keeps.
                if self.fold_type(t).is_none() {
                    self.note_ascribed_tree_constant(node, te, own_ty);
                }
                let te = node;
                self.note_written_this(te, ty);
                self.ascribed(te, t);
                // Its type stands as written to erasure (`Erasure.typedTyped`), the JVM's
                // qualifier of a member selected from it (`Program::ascribed_bits`).
                self.prog.mark_ascribed(te);
                if self.notes_type_trees() {
                    self.note_type_tree(te, t);
                    for p in self.written_paths(ty, false) {
                        self.note_type_tree(te, p);
                    }
                }
                if self.capturing() {
                    self.capture_wrap(te, Wrap::Ascribed(t));
                }
                if !self.inline.param_bindings.is_empty() {
                    *self.expr_marks.entry(te).or_default() |= super::MARK_RETYPED;
                }
                // `(Shape.Circle(1): Shape)` is a `Shape` to the member selected from it.
                if self.enum_case_new.map_or(false, |(e, _)| e == te) {
                    self.enum_case_new = None;
                }
                if self.constant_expr(te) {
                    self.ascribed_constant = Some(te);
                }
                // Whether or not `inner` is a constant yet (an inline parameter's read), as an
                // expansion's substitution gives it one.
                if self.fold_type(t).is_none() {
                    self.prog.mark_widened(te);
                }
                (te, t)
            }
            Expr::New(..) if self.in_converted_body() => self.type_hinted(e, expected, Self::type_new_expr),
            Expr::New(..) => self.type_new_expr(e, expected),
            Expr::NewAnon(d) => self.type_new_anon(d, span, expected),
            Expr::Interp(kind, parts, args) if kind == names::F_INTERP && self.scala_library_std() => self.type_linked_f_interp(parts, args, span),
            Expr::Interp(kind, parts, args) if kind != names::S_INTERP && kind != names::RAW_INTERP => {
                self.type_custom_interp(kind, parts, args, span, expected)
            }
            Expr::Interp(kind, parts, args) => self.type_interp(kind, parts, args, span),
            Expr::Derived => self.type_derived(expected, span),
            Expr::Return(value) => self.type_return(value, span),
            Expr::NullLit => self.type_null(),
            Expr::Throw(inner) => self.type_throw(inner, span),
            Expr::Try(index) => self.type_try(index, span, expected),
            Expr::Error => {
                self.error_nodes += 1;
                (self.prog.add(TExpr::Unit), ERROR)
            }
        }
    }

    pub(super) fn type_plain_if(&mut self, c: ExprId, t: ExprId, els: Option<ExprId>, expected: Option<TypeId>) -> (TExprId, TypeId) {
        {
            {
                let tc = self.check_expr(c, self.b.t_boolean);
                // Inside an inline expansion a condition that is a constant selects its branch,
                // as scalac's inliner does; the other branch is not typed, which is what ends
                // a recursion the arguments bound.
                if self.inline.depth > 0 {
                    let (reads, casts) = (self.inline.leaf_reads, self.inline.cast_reads);
                    let read = self.read_constant(tc, super::inline::Reads::Condition);
                    let cast = self.inline.cast_reads != casts;
                    // The condition a cast is in stays as a statement, and a call in it that waits
                    // for the inlining phase would stay unexpanded in a body typed here: such an
                    // `if` keeps both branches.
                    let read = read.filter(|_| !(cast && self.holds_pending_call(tc)));
                    if let Some(LitVal::Bool(taken)) = read {
                        let (te, ty) = match (taken, els) {
                            (true, _) => self.type_expr_adapted(t, expected),
                            (false, Some(els)) => self.type_expr_adapted(els, expected),
                            (false, None) => (self.prog.add(TExpr::Unit), self.b.t_unit),
                        };
                        let read_leaf = self.inline.leaf_reads != reads;
                        self.mark_folded_leaf(te, |_| read_leaf);
                        // A cast is evaluated where it stood: the condition stays before the
                        // branch it selects (`InlineTyper.typedIf`).
                        if cast {
                            let stmts = self.prog.stmts.push_slice(&[TStmt::Expr(tc)]);
                            let block = self.prog.add(TExpr::Block(stmts, te));
                            self.prog.set_type(block, ty);
                            return (block, ty);
                        }
                        return (te, ty);
                    }
                }
                let (te, ty) = self.type_if_branches(tc, t, els, expected);
                self.mark_taken_branch(tc, te, ty);
                // A condition the interpreter can evaluate leaves one branch in the output,
                // both having been typed.
                if self.inline.depth > 0 {
                    if let (TExpr::If(_, tt, tels), Some(LitVal::Bool(taken))) = (self.prog.expr(te), self.fold_by_eval(tc)) {
                        let te = match (taken, tels) {
                            (true, _) => tt,
                            (false, Some(x)) => x,
                            (false, None) => self.prog.add(TExpr::Unit),
                        };
                        self.mark_folded_leaf(te, |t| t.leaf_near(tc));
                        return (te, ty);
                    }
                }
                (te, ty)
            }
        }
    }

    fn type_if_branches(&mut self, tc: TExprId, t: ExprId, els: Option<ExprId>, expected: Option<TypeId>) -> (TExprId, TypeId) {
        {
            {
                let Some(els) = els else {
                    let mark = self.push_tested(tc);
                    let tt = self.check_expr(t, self.b.t_unit);
                    self.pop_tested(mark);
                    return (self.prog.add(TExpr::If(tc, tt, None)), self.b.t_unit);
                };
                if let Some(exp) = self.branch_expected(expected) {
                    let mark = self.push_tested(tc);
                    let (tt, ty1) = self.type_expr_adapted(t, Some(exp));
                    self.pop_tested(mark);
                    let (te, ty2) = self.type_expr_adapted(els, Some(exp));
                    let ty = self.joined_branches(exp, &[ty1, ty2]);
                    let e = self.prog.add(TExpr::If(tc, tt, Some(te)));
                    let annotated = self.has_runtime_checked(ty1) || self.has_runtime_checked(ty2);
                    let ty = if annotated { self.annotated_join_type(&[(tt, ty1, Some(t)), (te, ty2, Some(els))]).unwrap_or(ty) } else { ty };
                    if let Some(record) = self.branch_types.as_mut() {
                        record.insert(e, vec![ty1, ty2]);
                    }
                    return (e, ty);
                }
                let guide = self.branch_guide(expected);
                let mark = self.push_tested(tc);
                let (tt, ty1) = self.type_expr(t, Some(guide));
                self.pop_tested(mark);
                let (tt, ty1) = self.branch_to_var_bound(tt, ty1, expected, t, Some(guide));
                self.guide_with(guide, ty1);
                let (te, ty2) = self.type_expr(els, Some(guide));
                let (te, ty2) = self.branch_to_var_bound(te, ty2, expected, els, Some(guide));
                let mut branches = [(tt, ty1), (te, ty2)];
                self.harmonize_literals(&mut branches);
                // The variables the branches left open for the join are settled by it, as a
                // `match` settles its cases' (`if c then new Inv(1) else Inv.empty` is an `Inv[Int]`).
                let l = self.lub(branches[0].1, branches[1].1);
                let l = self.solve_bounded_in(l);
                let e = self.prog.add(TExpr::If(tc, tt, Some(te)));
                let annotated = self.has_runtime_checked(branches[0].1) || self.has_runtime_checked(branches[1].1);
                let l = if annotated { self.annotated_join_type(&[(branches[0].0, branches[0].1, Some(t)), (branches[1].0, branches[1].1, Some(els))]).unwrap_or(l) } else { l };
                if let Some(record) = self.branch_types.as_mut() {
                    record.insert(e, vec![branches[0].1, branches[1].1]);
                }
                (e, l)
            }
        }
    }

    /// A branch expected to be an open variable is converted into the variable's bound where it
    /// does not conform, as a single expression would be (`getOrElse(if c then u else n)` with
    /// the result expected to be a `Node` and a conversion of `u` to `Node`).
    /// The reference types every branch against the one `?B` in the branches' order, an earlier branch's type
    /// becoming its lower bound (`typedIf`, `typedMatch`'s cases, `typedTry`: the body then the handlers): a later
    /// branch that does not fit is adapted again where that bound defines the variable (`f(x => if x > 0 then ()
    /// else tick())` for `f[B <: Unit]`: the `else` dropped to `Unit`), where the first such branch is refused.
    /// The branches' guide (`branch_guide`) is that variable here: it holds the expected variable's bounds and the
    /// types `guide_with` gave it of the branches typed before.
    pub(super) fn branch_to_var_bound(&mut self, te: TExprId, ty: TypeId, expected: Option<TypeId>, e: ExprId, guide: Option<TypeId>) -> (TExprId, TypeId) {
        let expected = match guide {
            Some(g) if matches!(expected.map(|t| self.types.get(t)), Some(Type::Var(_))) => Some(g),
            _ => expected,
        };
        if !matches!(expected.map(|t| self.deref(t)).map(|t| self.types.get(t)), Some(Type::Var(_))) {
            // A variable that the adaptation of an earlier branch defined: this branch is adapted against what
            // the variable is now, as each branch is adapted against the expected type as it stands.
            if let Some(exp) = expected.filter(|&t| matches!(self.types.get(t), Type::Var(_))) {
                // A written branch construct had its own branches adapted against the variable.
                if self.written_branches(e) {
                    return (te, ty);
                }
                let span = self.cur_ast().expr_span(e);
                let instance = self.zonk(exp);
                let m = self.attempt();
                let adapted = self.adapt_typed(te, ty, instance, span);
                let Some(adapted) = self.kept_if_recovered(m, adapted, instance) else { return (te, ty) };
                self.refuse_method_value_dropped(e, te, ty, adapted.1);
                return adapted;
            }
            return (te, ty);
        }
        let span = self.cur_ast().expr_span(e);
        let adapted = self.widen_lambda_result(te, ty, expected, Some(e), span);
        self.refuse_method_value_dropped(e, te, ty, adapted.1);
        adapted
    }

    /// `new p.C(..)` of a library body hands `C` the prefix `p` as its enclosing instance, in
    /// the place of the capture the constructor takes first.
    #[cold]
    #[inline(never)]
    pub(super) fn pass_new_outer(&mut self, e: ExprId, te: TExprId, ty: TypeId) {
        let Some(&outer) = self.cur_ast().new_outers.get(&e) else { return };
        let mut at = te;
        while let TExpr::Block(_, value) = self.prog.expr(at) {
            at = value;
        }
        let (c, args) = match self.prog.expr(at) {
            TExpr::New(c, args) => (c, args),
            TExpr::NewVia(s, args) => match self.syms.sym(s).owner {
                Owner::Class(c) => (c, args),
                _ => return,
            },
            _ => return,
        };
        let Some(k) = self.outer_class(c) else { return };
        if args.len == 0 {
            return;
        }
        let (outer_te, outer_ty) = self.type_expr(outer, None);
        // The written prefix names the class through an alias whose expansion carries its own
        // prefix (`new API.Tag` of an export's `type Tag = HtmlTagOf.Tag`): a value of no class
        // the made one is nested in. The enclosing instance is the class type's prefix, as
        // dotty's `ExplicitOuter.outerPrefix` dealiases `tpt.tpe` and passes `singleton(prefix)`
        // (an object's module, `prefix_value`).
        if let Type::Nested(p, _) = self.types.get(ty) {
            let written = self.class_of(outer_ty);
            if written.is_some_and(|w| w != k && !self.derives_from(w, k)) {
                if let Some(v) = self.prefix_value(p) {
                    self.pass_outer(te, v);
                    return;
                }
            }
        }
        self.pass_outer(te, outer_te);
    }

    /// The construction `te` of a class nested in a class (under the blocks of its arguments'
    /// temporaries) takes `outer` as its enclosing instance.
    pub(super) fn pass_outer(&mut self, te: TExprId, outer: TExprId) {
        let mut at = te;
        while let TExpr::Block(_, value) = self.prog.expr(at) {
            at = value;
        }
        self.pass_outer_from(te, at, outer);
    }

    /// `pass_outer` of the construction `at` under `te`, the defaults bound on the way included.
    fn pass_outer_from(&mut self, te: TExprId, at: TExprId, outer: TExprId) {
        let (TExpr::New(_, args) | TExpr::NewVia(_, args)) = self.prog.expr(at) else { return };
        if args.len == 0 {
            return;
        }
        match self.prog.expr(at) {
            TExpr::New(c, _) => self.pass_outer_to_defaults(te, DefaultOf::Ctor(c), outer),
            TExpr::NewVia(s, _) => self.pass_outer_to_defaults(te, DefaultOf::Method(s), outer),
            _ => {}
        }
        let mut items = self.prog.expr_list(args).to_vec();
        items[0] = outer;
        let l = self.prog.list(&items);
        self.prog.exprs[at.idx()] = match self.prog.expr(at) {
            TExpr::NewVia(s, _) => TExpr::NewVia(s, l),
            TExpr::New(c, _) => TExpr::New(c, l),
            _ => unreachable!(),
        };
    }

    /// `pass_outer` for a method's application that constructs (a case class's `copy`, a
    /// companion's synthesized `apply`), the construction under the closure of one eta-expanded
    /// over a missing list included.
    pub(super) fn pass_outer_applied(&mut self, te: TExprId, outer: TExprId) {
        let mut at = te;
        loop {
            match self.prog.expr(at) {
                TExpr::Block(_, value) => at = value,
                TExpr::Lambda(_, body) => at = body,
                _ => break,
            }
        }
        // Every default of the call is selected on the companion of the creation's prefix
        // (`Applications.findDefaultGetter`), one lifted out of the construction for a later
        // clause's default included (`liftFun`), bound in the blocks above it.
        self.pass_outer_from(te, at, outer);
    }

    /// The construction `te` of a class through the prefix `p` of its type where the `new` writes
    /// none (`import o.*; new Inner(1)`, `new A` for `type A = o.Inner`) takes the prefix's value
    /// as its enclosing instance, dotty's outer argument from `tpt.tpe.prefix`.
    pub(super) fn prefix_outer(&mut self, te: TExprId, p: TypeId) {
        if let Some(outer) = self.prefix_value(p) {
            self.pass_outer(te, outer);
        }
    }

    /// The value of the path `p` as an expression where the typer stands, dotty's `ref` of a
    /// prefix: `C.this`, a local or a top-level val, a val selected through a path, an object; a
    /// forwarder on the path its application (`forwarder_value`), placed at the forwarder, a
    /// prefix having no place of its own.
    pub(super) fn prefix_value(&mut self, p: TypeId) -> Option<TExprId> {
        match self.types.get(p) {
            Type::This(k) => Some(self.this_ref(k)),
            Type::Term(s) => {
                let span = self.syms.sym(s).span;
                self.stable_path_expr(s, span, true)
            }
            Type::Select(q, s) => {
                let q = self.widen_if_unstable(q);
                let recv = self.prefix_value(q)?;
                if self.is_path_method(s) {
                    let span = self.syms.sym(s).span;
                    return self.forwarder_value(Some((recv, q)), s, span);
                }
                let field = self.prog.add(TExpr::Field(recv, s));
                // `ref`'s: the class's own parameter accessor on its `this` is an `Ident` (`prefixIsElidable`).
                if let Type::This(k) = self.types.get(q) {
                    self.mark_if_param_ident(k, s, field);
                }
                Some(field)
            }
            Type::Class(k, _) if self.syms.class(k).kind == ClassKind::Object => {
                let enclosing = self.env.frames.iter().any(|f| matches!(f, Frame::Class(x) if *x == k));
                Some(if enclosing { self.this_ref(k) } else { self.prog.add(TExpr::Module(k)) })
            }
            _ => None,
        }
    }

    /// The types the elements of a tuple of `n` are typed against where `expected` is expected:
    /// those of a tuple type of as many; `None` where they are typed alone.
    pub(super) fn tuple_expected_elements(&mut self, expected: Option<TypeId>, n: usize) -> Option<Vec<TypeId>> {
        self.concrete_expected(expected).and_then(|t| {
            match self.types.get(t) {
                Type::Class(c, args) if self.is_tuple_class(c) => {
                    let items = self.types.items(args).to_vec();
                    (items.len() == n).then_some(items)
                }
                _ => None,
            }
        })
    }

    pub fn type_tuple(&mut self, ids: &[ExprId], expected: Option<TypeId>) -> (TExprId, TypeId) {
        let exp_elems = self.tuple_expected_elements(expected, ids.len());
        let mut tes = Vec::with_capacity(ids.len());
        let mut tys = Vec::with_capacity(ids.len());
        for (i, &id) in ids.iter().enumerate() {
            let exp = exp_elems.as_ref().map(|v| v[i]);
            // An element is an argument of `Tuple2.apply`, whose formal is a type variable: an
            // unsuffixed decimal there is a `Double` (`Typer.typedNumber`), which no expected
            // `Float` converts (`Constants.convertTo` takes no `Double` to a `Float`), as a
            // branch's or a block's result is.
            let typed_exp = match exp {
                Some(x) if self.deref_canonical(x) == self.b.t_float && self.decimal_result(id) => None,
                _ => exp,
            };
            // A source integer literal there is read as `typedNumber` reads it against that type variable: an
            // `Int`'s digits (`(0xffffffff, 1)` for a `(Long, Int)` holds -1), the constant then converted to the
            // element's class as for any constant.
            let number = self.source_number(id);
            let (te, ty) = match (number, exp.and_then(|x| self.concrete_expected(Some(x)))) {
                (Some(n), Some(x)) => {
                    let (te, ty) = self.type_expr(n, None);
                    let at = self.cur_ast().expr_span(n);
                    self.int_constant_as(te, ty, x, at)
                }
                _ => self.type_expr(id, typed_exp),
            };
            // An element expected to be an open variable takes what its bounds ask, as an
            // argument of `Tuple2.apply` does under scalac: `(xs.size, m)` for a `(B, M)`
            // whose `B` the expected `Long` bounds is widened.
            let (te, ty) = match exp.and_then(|x| self.concrete_expected(Some(x))) {
                Some(x) => (self.adapt(te, ty, x, self.cur_ast().expr_span(id)), x),
                None => {
                    let (te, ty) = self.branch_to_var_bound(te, ty, exp, id, None);
                    // The element is `Tuple2.apply`'s argument, its type the lower bound of the
                    // parameter's variable, which is instantiated widened (`widenInferred`):
                    // `(1, "a")` is an `(Int, String)` unless the expected element keeps the constant.
                    (te, self.widen_inferred(ty, exp.as_slice()))
                }
            };
            tes.push(te);
            tys.push(ty);
        }
        let span = ids.first().map_or(Span::default(), |&e| self.cur_ast().expr_span(e));
        self.construct_tuple(&tes, &tys, span)
    }

    /// The tuple of the typed elements `tes` of types `tys`: `TupleN`'s construction with its type
    /// arguments recorded for the products, a TupleXXL's past 22.
    pub(super) fn construct_tuple(&mut self, tes: &[TExprId], tys: &[TypeId], span: Span) -> (TExprId, TypeId) {
        let ty = self.tuple_type(tys);
        let class = self.tuple_class(tes.len());
        let te = match (tes.len() > 22).then(|| self.tuple_xxl_value(tes, span)).flatten() {
            Some(te) => te,
            None => {
                let l = self.prog.list(tes);
                self.prog.add(TExpr::New(class, l))
            }
        };
        // A TupleXXL's construction is a call, which records its own.
        if self.capturing() && tes.len() <= 22 {
            self.capture_targs(te, tys);
        }
        if self.deps.is_some() {
            self.deps_node(te, super::deps::Node::Apply(class));
        }
        (te, ty)
    }

    /// Whether a result of `e` is an unsuffixed decimal literal: itself, parenthesised, a
    /// block's last expression, a branch of an `if`, a `match` or a `try`.
    fn decimal_result(&self, e: ExprId) -> bool {
        let ast = self.cur_ast();
        match ast.expr(e) {
            Expr::DecimalLit(_) => true,
            Expr::Parens(inner) => self.decimal_result(inner),
            Expr::Block(l) => matches!(ast.stmt_list(l).last(), Some(&Stmt::Expr(last)) if self.decimal_result(last)),
            Expr::If(_, t, f) => self.decimal_result(t) || f.is_some_and(|f| self.decimal_result(f)),
            Expr::Match(_, cases) => ast.case_list(cases).iter().any(|c| self.decimal_result(c.body)),
            Expr::Try(i) => {
                let t = ast.try_expr(i);
                self.decimal_result(t.body) || ast.case_list(t.cases).iter().any(|c| self.decimal_result(c.body))
            }
            _ => false,
        }
    }

    /// `id"a${x}b"` stands for `StringContext("a", "b").id(x)`.
    /// `return e` leaves the enclosing method, which needs a declared result type, as in scalac.
    fn type_return(&mut self, value: Option<ExprId>, span: Span) -> (TExprId, TypeId) {
        // Under the definition check a method nested in the body is what a `return` leaves when
        // it has one; the inline method itself has none (`return_to` is taken for its body).
        let checked = self.inline_under_check().filter(|_| self.return_to.is_none());
        if let Some(callee) = self.inline.sites.last().map(|s| s.callee).or(checked) {
            let name = self.name_str(self.syms.sym(callee).name);
            self.error(span, format!("No explicit return allowed from inlineable method {}", name));
            let te = match value {
                Some(e) => self.type_expr(e, None).0,
                None => self.prog.add(TExpr::Unit),
            };
            return (te, NOTHING);
        }
        let target = match self.return_to {
            Some((name, Some(ty), _)) => Some((name, ty)),
            Some((name, None, _)) => {
                let name = self.interner.get(name).to_string();
                self.error(span, format!("method {} has a return statement; it needs a result type", name));
                None
            }
            None => {
                self.error(span, "return outside method definition");
                None
            }
        };
        let te = match (value, target) {
            (Some(e), Some((_, ty))) => self.check_expr(e, ty),
            (Some(e), None) => self.type_expr(e, None).0,
            (None, Some((_, ty))) => {
                let unit = self.prog.add(TExpr::Unit);
                self.adapt(unit, self.b.t_unit, ty, span)
            }
            (None, None) => self.prog.add(TExpr::Unit),
        };
        let ret = self.prog.add(TExpr::Return(te));
        if self.capturing() {
            if let Some((_, _, from)) = self.return_to {
                self.capture_form(ret, Form::Return(from));
            }
        }
        self.returns.push((ret, span));
        (ret, NOTHING)
    }

    /// `s"..."` and `raw"..."`: every argument is evaluated before any is rendered, as
    /// scalac's. Rendering as the arguments are evaluated can only differ where an effectful
    /// argument follows one whose rendering could see the effect, an object rather than a
    /// number or a string; the arguments are bound to temporaries first then.
    fn type_interp(&mut self, kind: Name, parts: ListRef, args: ListRef, span: Span) -> (TExprId, TypeId) {
        let ast = self.cur_ast();
        let part_ids = &ast.str_lists[parts.range()];
        let arg_ids = ast.expr_list(args);
        let mut typed = Vec::with_capacity(arg_ids.len());
        let mut object_seen = false;
        let mut reorders = false;
        for &a in arg_ids {
            let (te, ty) = self.type_expr(a, None);
            let ty = self.solve_in(ty);
            self.lint_interpolated(ty, ast.expr_span(a));
            if object_seen && !self.is_stable(te) {
                reorders = true;
            }
            object_seen |= self.str_kind(ty) == StrKind::Generic;
            typed.push((te, ty));
        }
        let mark = self.hoisted.len();
        if reorders {
            for (te, ty) in typed.iter_mut() {
                // A hole is an argument of `StringContext.s(args: Any*)`: a value class's value is
                // held as the reference it was made, its null kept, as dotty's `Boxing.adaptToType`
                // passes a tree that conforms already (a JVM local of the class's type is its
                // underlying value).
                let held = match self.types.get(*ty) {
                    Type::Class(c, _) if self.syms.class(c).value_class => ANY,
                    _ => *ty,
                };
                *te = self.hoist(*te, held, span);
            }
        }
        let mut items = Vec::with_capacity(part_ids.len() + arg_ids.len());
        for (i, p) in part_ids.iter().enumerate() {
            let text = ast.str(*p);
            if kept_part(text, i) {
                let r = self.prog.add_str(text);
                items.push(self.prog.add(TExpr::Str(r)));
            }
            if let Some(&(te, ty)) = typed.get(i) {
                items.push(self.to_str(te, ty));
            }
        }
        let l = self.prog.list(&items);
        let te = self.prog.add(TExpr::StrConcat(l));
        self.interpolations.insert(te, ());
        if self.capturing() {
            self.capture_interp(te, kind, parts);
        }
        (self.wrap_hoisted(mark, te), self.b.t_string)
    }

    /// The interpolation `te` of the parts `parts`: each part as written, which the
    /// concatenation holds processed (an `s` interpolation's escapes) or leaves out (an empty
    /// one).
    #[cold]
    #[inline(never)]
    fn capture_interp(&mut self, te: TExprId, kind: Name, parts: ListRef) {
        let types: Vec<TypeId> = parts.range().map(|i| {
            let written = self.written_part(i);
            self.types.lit(LitVal::Str(self.interner.intern(&written)))
        }).collect();
        let parts = self.types.list(&types);
        self.capture_form(te, Form::Interp { kind, parts });
    }

    /// `f"..."` against scala-library, whose `StringContext.f` is a macro scalac expands into a
    /// `format`: the std's `formatInterpolation` over the parts and the arguments.
    fn type_linked_f_interp(&mut self, parts: ListRef, args: ListRef, span: Span) -> (TExprId, TypeId) {
        let ast = self.cur_ast();
        let part_ids: Vec<_> = ast.str_lists[parts.range()].to_vec();
        let arg_ids: Vec<ExprId> = ast.expr_list(args).to_vec();
        let Some(format) = self.std_def("formatInterpolation") else {
            self.error_by(crate::source::Group::Own, span, "formatInterpolation is missing from the standard library");
            return (self.prog.add(TExpr::Unit), ERROR);
        };
        let mut strs = Vec::with_capacity(part_ids.len());
        for p in part_ids {
            let text = self.cur_ast().str(p).to_string();
            let r = self.prog.add_str(&text);
            strs.push(self.prog.add(TExpr::Str(r)));
        }
        let mut values = Vec::with_capacity(arg_ids.len());
        for (i, a) in arg_ids.into_iter().enumerate() {
            let (te, ty) = self.check_expr_own(a, ANY);
            self.lint_formatted_part(ty, i, parts);
            values.push(te);
        }
        let (t_string, array) = (self.b.t_string, self.b.array);
        let part_list = self.prog.list(&strs);
        let parts_array = self.prog.add(TExpr::ArrayLit(part_list));
        let parts_ty = self.applied_class(array, &[t_string]);
        self.prog.set_type(parts_array, parts_ty);
        let value_list = self.prog.list(&values);
        let values_array = self.prog.add(TExpr::ArrayLit(value_list));
        let values_ty = self.applied_class(array, &[ANY]);
        self.prog.set_type(values_array, values_ty);
        let call_args = self.prog.list(&[parts_array, values_array]);
        let call = super::apply::MethodCall { recv: None, sym: format, owner_subst: Vec::new(), ext_recv: None, prefix: None, refined: None };
        (self.build_call(&call, call_args), t_string)
    }

    fn type_custom_interp(
        &mut self,
        id: Name,
        parts: ListRef,
        args: ListRef,
        span: Span,
        expected: Option<TypeId>,
    ) -> (TExprId, TypeId) {
        let ast = self.cur_ast();
        // An `f` interpolation's arguments are typed as `Any`, each checked as its conversion
        // takes it (`--wtostring-interpolated`).
        let list = if id == names::F_INTERP {
            let mut typed = Vec::with_capacity(args.len as usize);
            for (i, &a) in ast.expr_list(args).iter().enumerate() {
                let (te, ty) = self.check_expr_own(a, ANY);
                self.lint_formatted_part(ty, i, parts);
                typed.push(ArgSrc::Typed(te, ANY));
            }
            ArgList { args: typed, using: false, span, fun: ArgList::NO_FUN }
        } else {
            ArgList { args: ast.expr_list(args).iter().map(|&a| ArgSrc::Ast(a)).collect(), using: false, span, fun: ArgList::NO_FUN }
        };
        let Some(class) = self.string_context_class() else {
            self.error_by(crate::source::Group::Own, span, "StringContext is missing from the standard library");
            return (self.prog.add(TExpr::Unit), ERROR);
        };
        self.complete_class(class);
        let mut items = Vec::with_capacity(parts.len as usize);
        for &p in &ast.str_lists[parts.range()] {
            let r = self.prog.add_str(ast.str(p));
            items.push(self.prog.add(TExpr::Str(r)));
        }
        let l = self.prog.list(&items);
        let seq = self.prog.add(TExpr::SeqLit(l));
        if self.capturing() {
            self.capture_form(seq, Form::Repeated(self.b.t_string));
            self.capture_written_parts(parts, &items);
        }
        let ctor_args = self.prog.list(&[seq]);
        let context = self.prog.add(TExpr::New(class, ctor_args));
        let context_ty = self.types.class(class, &[]);
        self.apply_member(context, context_ty, id, None, vec![list], span, expected)
    }

    /// A library body's local val or member with the type scalac inferred: where its
    /// initialiser does not check against that type, the val takes the initialiser's own; a
    /// member keeps its signature, which erases alike.
    pub(super) fn type_inferred_val(&mut self, rhs: ExprId, declared: TypeId) -> (TExprId, TypeId) {
        let key = (self.env.file, rhs, Some(declared));
        match self.inferred_val_outcomes.get(&key) {
            Some(true) => {
                let (init, ty) = self.type_expr(rhs, None);
                return (init, self.solve_inferred(ty));
            }
            Some(false) => return (self.check_expr(rhs, declared), declared),
            None => {}
        }
        // Each typing that may not check is an attempt of its own, which
        // fails where it reports an error: a type the reader left an error node reports none.
        let mark = self.attempt();
        let init = self.check_expr(rhs, declared);
        if !self.attempt_reported_error(&mark) {
            self.close(mark);
            return (init, declared);
        }
        self.retract(mark);
        let mark = self.attempt();
        let (init, ty) = self.type_expr(rhs, None);
        let own = ty != ERROR && !self.attempt_reported_error(&mark);
        self.inferred_val_outcomes.insert(key, own);
        if own {
            self.close(mark);
            return (init, self.solve_inferred(ty));
        }
        self.retract(mark);
        (self.check_expr(rhs, declared), declared)
    }

    fn type_new_expr(&mut self, e: ExprId, expected: Option<TypeId>) -> (TExprId, TypeId) {
        let Expr::New(ty, args) = self.cur_ast().expr(e) else { unreachable!() };
        let span = self.cur_ast().expr_span(e);
        let part = self.body_part(super::profile::Part::Apply);
        let prefixed = self.cur_ast().new_outers.contains_key(&e);
        let imported = if prefixed { None } else { self.new_import_prefix(ty) };
        let outer_prefixed = std::mem::replace(&mut self.new_prefixed, prefixed || imported.is_some());
        let outer_new = std::mem::replace(&mut self.explicit_new, true);
        let journal = self.unused.journal_len();
        // The first list applies `New(T)`, which ends with the type (`Migrations.checkParentheses`).
        let fun = super::apply::FunEnd::at(self.cur_ast().ty_end(ty));
        let typed = self.type_new(ty, &[(args, false, span, fun)], false, span, expected);
        if self.unused.defs_on() {
            self.ignore_self_construction_args(typed.0, journal);
        }
        self.explicit_new = outer_new;
        self.new_prefixed = outer_prefixed;
        self.part_end(part);
        self.new_enclosing_instance(e, typed, prefixed);
        // The class type `new` writes is a type tree of the node (`InlineDefinition::type_trees`).
        if self.notes_type_trees() {
            self.note_type_tree(typed.0, typed.1);
        }
        // A class named through an import of a value's members takes the value as its enclosing
        // instance, where its type carries no prefix that passed it.
        if let Some(v) = imported.filter(|_| !matches!(self.types.get(typed.1), Type::Nested(..))) {
            if let Some((outer, _)) = self.import_value_ref(v, span) {
                self.pass_outer(typed.0, outer);
            }
        }
        typed
    }

    /// The construction `typed` of the `new` expression `e`, with one argument list or several,
    /// takes its enclosing instance from the prefix the `new` writes (`prefixed`) or else from its
    /// type's (dotty's outer argument from `tpt.tpe.prefix`).
    pub(super) fn new_enclosing_instance(&mut self, e: ExprId, typed: (TExprId, TypeId), prefixed: bool) {
        if prefixed {
            self.pass_new_outer(e, typed.0, typed.1);
        } else if let Type::Nested(p, _) = self.types.get(typed.1) {
            self.prefix_outer(typed.0, p);
        }
    }

    /// The imported value whose class the class of `new C` is nested in, where `C` is named
    /// without a prefix through an import of the value's members: the type the import gives is
    /// `v.C` (dotty's `Typer.findRef`, its `selection` of the import's site), whose prefix is
    /// the enclosing instance (`ExplicitOuter`'s `outerPrefix`).
    fn new_import_prefix(&mut self, ty: TyExprId) -> Option<super::ValueImport> {
        let head = match self.cur_ast().ty(ty) {
            TyExpr::Apply(f, _) => f,
            _ => ty,
        };
        let TyExpr::Name(n) = self.cur_ast().ty(head) else { return None };
        if self.import_count() == 0 {
            return None;
        }
        let super::resolve::TypeRef::ValueMember(v, member) = self.lookup_type(n)? else { return None };
        self.value_nested_class(v, member).is_some().then_some(v)
    }

    /// `new C[T](args)`, also with the argument lists an anonymous class expression collects.
    /// A class nested in a class is constructed through the prefix of its type (`new o.I`, `new
    /// I` imported from `o`, an alias of `o.I`), its type that class through that prefix, as
    /// dotty's `newExpr` types it; the prefix's value is its outer instance (`prefix_outer`).
    pub fn type_new(
        &mut self,
        ty: TyExprId,
        args: &[(ListRef, bool, Span, super::apply::FunEnd)],
        first_written: bool,
        span: Span,
        expected: Option<TypeId>,
    ) -> (TExprId, TypeId) {
        let ast = self.cur_ast();
        let (head, targs) = match ast.ty(ty) {
            TyExpr::Apply(f, ta) if self.dropped_type_list == Some(ta.start) => {
                self.dropped_type_list = None;
                (f, None)
            }
            TyExpr::Apply(f, ta) => (f, Some(ta)),
            _ => (ty, None),
        };
        let ctor = self.resolve_type_ctor(head);
        let (ctor, prefix) = match self.types.get(ctor) {
            Type::Nested(p, class) => (class, Some(p)),
            Type::Lambda(ps, body) => match self.types.get(body) {
                Type::Nested(p, class) => (self.types.mk(Type::Lambda(ps, class)), Some(p)),
                _ => (ctor, None),
            },
            _ => (ctor, None),
        };
        let Some(prefix) = prefix else { return self.type_new_class(ctor, head, targs, args, first_written, span, expected) };
        // The prefix of a `new`'s class is an immutable path (dotty's `checkClassType`, E083).
        if !self.types.is_path(prefix) && !matches!(self.types.get(prefix), Type::Class(k, _) if self.syms.class(k).kind == ClassKind::Object) {
            let msg = format!("{} is not a valid class prefix, since it is not an immutable path", self.show(prefix));
            self.error_by(crate::source::Group::PostTyper, span, msg);
        }
        let outer_prefixed = std::mem::replace(&mut self.new_prefixed, true);
        self.ctor_prefix = Some(prefix);
        // The enclosing instance the prefix gives, known before the arguments (`creation_outer`).
        let class = match self.types.get(ctor) {
            Type::Ctor(c) | Type::Class(c, _) => Some(c),
            _ => None,
        };
        let early = match class {
            Some(c) if self.outer_class(c).is_some() => self.prefix_value(prefix).map(|o| (c, o)),
            _ => None,
        };
        let outer_creation = self.creation_outer;
        self.creation_outer = early.or(outer_creation);
        let (te, t) = self.type_new_class(ctor, head, targs, args, first_written, span, expected);
        self.creation_outer = outer_creation;
        self.ctor_prefix = None;
        self.new_prefixed = outer_prefixed;
        if t == ERROR {
            return (te, t);
        }
        (te, self.nested_type(prefix, t))
    }

    #[allow(clippy::too_many_arguments)]
    fn type_new_class(
        &mut self,
        ctor: TypeId,
        head: TyExprId,
        targs: Option<ListRef>,
        args: &[(ListRef, bool, Span, super::apply::FunEnd)],
        first_written: bool,
        span: Span,
        expected: Option<TypeId>,
    ) -> (TExprId, TypeId) {
        let ast = self.cur_ast();
        let alias_class = match self.types.get(ctor) {
            Type::Lambda(_, rhs) => {
                let rhs = self.dealias(rhs);
                match self.types.get(rhs) {
                    Type::Class(c, _) => Some(c),
                    _ => None,
                }
            }
            _ => None,
        };
        let applied_alias_class = match self.types.get(ctor) {
            Type::Alias(..) => {
                let instance = self.dealias(ctor);
                match self.types.get(instance) {
                    Type::Class(c, _) => Some((c, instance)),
                    _ => None,
                }
            }
            _ => None,
        };
        let class = match self.types.get(ctor) {
            Type::Ctor(c) | Type::Class(c, _) => c,
            // `new T[A]` for `type T[A] = C[A]`, a parameterised alias of a class (scala-library's
            // `scala.::` over `immutable.::`).
            Type::Lambda(ps, rhs) if matches!(self.types.get(rhs), Type::Class(_, args) if self.types.items(args).iter().zip(self.types.items(ps)).all(|(&a, &p)| self.same_type(a, p)) && self.types.items(args).len() == self.types.items(ps).len()) => {
                match self.types.get(rhs) {
                    Type::Class(c, _) => c,
                    _ => unreachable!(),
                }
            }
            // `new A[T](args)` for `type A[X] = C[F, X]`, an alias that fixes some of its class's
            // arguments: the class constructed at the alias's expansion. A library body may spell
            // it with the class's own arguments (`new A[F, T]`), as Scala 3.3 pickles it.
            Type::Lambda(ps, _) if alias_class.is_some() => {
                let c = alias_class.unwrap();
                let written = targs.map_or(0, |l| l.len as usize);
                if written == self.class_arity(c) && written != self.types.items(ps).len() && self.is_body_file(self.env.file) {
                    let lists = self.new_arg_lists(args, span);
                    return self.apply_callee(super::apply::Callee::Ctor(c), targs, lists, span, expected);
                }
                // Unapplied, it constructs the class with all of the class's arguments inferred,
                // those the alias fixes included (scalac's `new A(1, 2)` is a `C[Int, Int]`).
                if targs.is_none() {
                    let lists = self.new_arg_lists(args, span);
                    return self.apply_callee(super::apply::Callee::Ctor(c), None, lists, span, expected);
                }
                let Some(l) = targs.filter(|_| written == self.types.items(ps).len()) else {
                    let alias = match ast.ty(head) {
                        TyExpr::Name(n) | TyExpr::Select(_, n) => self.name_str(n),
                        _ => String::new(),
                    };
                    let msg = if written > self.types.items(ps).len() { format!("Too many type arguments for {}", alias) } else { "only classes can be instantiated with new".to_string() };
                    self.error(span, msg);
                    return (self.prog.add(TExpr::Unit), ERROR);
                };
                let arg_tys: Vec<TypeId> = ast.ty_list(l).to_vec().into_iter().map(|a| self.resolve_type_ctor(a)).collect();
                let instance = self.applied_ctor(ctor, &arg_tys);
                let instance = self.dealias(instance);
                let lists = self.new_arg_lists(args, span);
                let (te, ty) = self.apply_callee(super::apply::Callee::Ctor(c), None, lists, span, Some(instance));
                return (te, if ty == ERROR { ty } else { instance });
            }
            // The same alias already applied, as a library body's `new` names it.
            Type::Alias(..) if targs.is_none() && applied_alias_class.is_some() => {
                let (c, instance) = applied_alias_class.unwrap();
                let lists = self.new_arg_lists(args, span);
                let (te, ty) = self.apply_callee(super::apply::Callee::Ctor(c), None, lists, span, Some(instance));
                return (te, if ty == ERROR { ty } else { instance });
            }
            _ => {
                if ctor != ERROR {
                    self.error(span, "only classes can be instantiated with new");
                }
                return (self.prog.add(TExpr::Unit), ERROR);
            }
        };
        // `new AnyRef`, the plain object of a lock or a token.
        if class == self.b.any_ref && args.iter().all(|(l, _, _, _)| l.is_empty()) {
            return (self.prog.add(TExpr::New(class, ListRef::EMPTY)), self.b.t_any_ref);
        }
        if class == self.b.array {
            if let [(l, false, _, _)] = args {
                if let [len] = ast.expr_list(*l) {
                    return self.new_array(targs, *len, span, expected);
                }
            }
        }
        // `new C` before the lists of a constructor whose first clause is a using clause
        // (`new C(using q)(a)`, and a jar body's `new C(q)(a)` once its given list is
        // dropped): nothing is written for the first clause.
        let args = match args {
            [(first, false, _, _), rest @ ..] if first.is_empty() && !rest.is_empty() && !first_written => {
                self.complete_class(class);
                match self.syms.class(class).ctor.first() {
                    Some(clause) if clause.is_using && !clause.params.is_empty() => rest,
                    _ => args,
                }
            }
            _ => args,
        };
        let lists: Vec<ArgList> = args
            .iter()
            .map(|&(l, using, span, fun)| ArgList {
                args: ast.expr_list(l).iter().map(|&a| ArgSrc::Ast(a)).collect(),
                using,
                span,
                fun,
            })
            .collect();
        // `new String(chars, offset, count)`, `new Integer(1)` and the other constructors of a
        // class whose values are primitives are the platform layer's `new<Class>` of its
        // companion (`java.lang.String.newString`), as Scala.js sends those of its hijacked
        // classes to the companion's `new` (`JSCodeGen.genNewHijackedClass`).
        if let Some(simple) = self.hijacked_class(class) {
            if let Some(c) = self.java_lang_object(simple) {
                let recv = self.prog.add(TExpr::Module(c));
                let recv_ty = self.types.class(c, &[]);
                let name = self.interner.intern(&format!("new{}", simple));
                return self.apply_member(recv, recv_ty, name, None, lists, span, expected);
            }
        }
        self.apply_callee(super::apply::Callee::Ctor(class), targs, lists, span, expected)
    }

    /// The simple name of a class of `java.lang` whose values are primitives: the builtin string
    /// and the boxes.
    fn hijacked_class(&mut self, class: ClassId) -> Option<&'static str> {
        if class == self.b.string {
            return Some("String");
        }
        let name = self.name_str(self.syms.class(class).name);
        let simple = ["Integer", "Long", "Short", "Byte", "Double", "Float", "Boolean", "Character"].into_iter().find(|&n| n == name)?;
        (self.entered_java_lang_class(simple) == Some(class)).then_some(simple)
    }

    /// The written lists of a `new`, each with the span of its application (the `new` with the
    /// lists up to it) and the function tree it applies.
    fn new_arg_lists(&self, args: &[(ListRef, bool, Span, super::apply::FunEnd)], _span: Span) -> Vec<ArgList> {
        let ast = self.cur_ast();
        args.iter().map(|&(l, using, span, fun)| ArgList { args: ast.expr_list(l).iter().map(|&a| ArgSrc::Ast(a)).collect(), using, span, fun }).collect()
    }

    /// `new Array[T](n)`: `n` elements holding the zero of `T`, through `scala.newArray`.
    fn new_array(&mut self, targs: Option<ListRef>, len: ExprId, span: Span, expected: Option<TypeId>) -> (TExprId, TypeId) {
        let elem = match targs.map(|l| self.cur_ast().ty_list(l).to_vec()) {
            Some(ts) if ts.len() == 1 => self.resolve_type(ts[0]),
            _ => {
                self.error(span, "new Array takes one type argument");
                ERROR
            }
        };
        let name = self.interner.intern("newArray");
        let Some(sym) = self.syms.entry_named(self.interner, self.b.scala_pkg, name).and_then(|e| e.term) else {
            self.error_by(crate::source::Group::Own, span, "Array cannot be instantiated without the standard library");
            return (self.prog.add(TExpr::Unit), ERROR);
        };
        if let Some(made) = self.new_array_by_class_tag(elem, len, span) {
            return made;
        }
        let zero = self.zero_of(elem).unwrap_or_else(|| self.prog.add(TExpr::Null));
        let lists = vec![ArgList { args: vec![ArgSrc::Ast(len), ArgSrc::Typed(zero, elem)], using: false, span, fun: ArgList::NO_FUN }];
        let callee = super::apply::Callee::Method { recv: None, sym, owner_subst: Vec::new(), prefix: None, refined: None };
        self.apply_callee(callee, None, lists, span, expected)
    }

    /// `new Array[T](n)` for an element type only a `ClassTag` knows is scalac's
    /// `evidence.newArray(n)`: the array's kind and its zero come from the tag at run time.
    /// Outside the JVM, where evidence is erased and an array has no kind, the tag says the
    /// zero alone and only a type parameter needs one: any other element type is known where
    /// the array is made.
    fn new_array_by_class_tag(&mut self, elem: TypeId, len: ExprId, span: Span) -> Option<(TExprId, TypeId)> {
        let known = self.deref(elem);
        if matches!(self.types.get(known), Type::Class(..) | Type::Lit(_) | Type::Any | Type::Nothing) {
            return None;
        }
        // A class named through a path is a known element class too (scalac's `anewarray` of the class).
        if matches!(self.types.get(known), Type::Nested(..)) && self.tagged_path_class(known).is_some() {
            return None;
        }
        if !self.jvm && !matches!(self.types.get(known), Type::Param(_) | Type::AppParam(..)) {
            return None;
        }
        let tag_class = self.class_tag_class(true)?;
        let target = self.applied_class(tag_class, &[elem]);
        let Some(evidence) = self.resolve_given(target, span) else {
            let file = self.env.file;
            if !(self.source(file).is_std || self.in_jar(file) || self.is_body_file(file)) {
                let msg = format!("No ClassTag available for {}", self.show(elem));
                self.error(span, msg);
            }
            return None;
        };
        let name = self.interner.intern("newArray");
        let sym = *self.syms.class(tag_class).members.get(&name)?;
        let int = self.b.t_int;
        let (len, _) = self.type_expr(len, Some(int));
        let args = self.prog.list(&[len]);
        let array = self.applied_class(self.b.array, &[elem]);
        let call = super::apply::MethodCall { recv: Some(evidence), sym, owner_subst: Vec::new(), ext_recv: None, prefix: None, refined: None };
        let call = self.build_call(&call, args);
        self.prog.set_type(call, array);
        Some((call, array))
    }

    /// The class `this` names here: the innermost enclosing class that is no SAM lambda's,
    /// since a lambda has no `this` of its own.
    pub fn this_class(&self) -> Option<ClassId> {
        self.env.frames.iter().rev().find_map(|f| match f {
            Frame::Class(c) if !self.sam_classes.contains_key(c) => Some(*c),
            _ => None,
        })
    }

    /// `C.this` of an enclosing class; inside an inline expansion the receiver, with its type.
    pub(super) fn type_this_of(&mut self, c: ClassId) -> (TExprId, TypeId) {
        let this_ty = match self.inline_this_of(c) {
            Some(t) => t,
            None => self.syms.this_type(c),
        };
        (self.this_ref(c), this_ty)
    }

    /// The class `C.this` names: the innermost enclosing class called `name`.
    pub fn qualified_this_class(&self, name: Name) -> Option<ClassId> {
        self.env.frames.iter().rev().find_map(|f| match f {
            Frame::Class(c) if self.syms.class(*c).name == name => Some(*c),
            _ => None,
        })
    }

    pub(super) fn super_qualifying_class(&mut self, qual: Name, span: Span) -> Option<ClassId> {
        if qual == names::EMPTY {
            let class = self.this_class();
            if class.is_none() {
                self.error(span, "super can be used only in a class, object, or template");
            }
            class
        } else {
            let class = self.qualified_this_class(qual);
            if class.is_none() {
                self.error(span, format!("{} is not an enclosing class", self.name_str(qual)));
            }
            class
        }
    }

    /// Keeps the `self =>` alias of the class's definition on the class, where the lookup of
    /// every name reads it.
    pub(super) fn record_self_alias(&mut self, c: ClassId) {
        let info = self.syms.class(c);
        let alias = match info.def.map(|d| &self.ast(info.file).def(d).kind) {
            Some(ast::DefKind::Class(cls)) => cls.self_alias,
            Some(ast::DefKind::Given(g)) => g.self_alias,
            _ => return,
        };
        self.syms.class_mut(c).self_alias = alias;
    }

    /// The innermost class under typing, a SAM lambda's included: whose instance `this` is at
    /// run time.
    /// The class in whose parent's argument the code stands directly: the innermost frame of a class or of a
    /// class's constructor is a constructor's (`Frame::Ctor`). A class defined inside the argument has its own
    /// frame above it and is not in it.
    pub fn ctor_context(&self) -> Option<ClassId> {
        self.env.frames.iter().rev().find_map(|f| match f {
            Frame::Ctor(c) => Some(Some(*c)),
            Frame::Class(c) if !self.sam_classes.contains_key(c) => Some(None),
            _ => None,
        }).flatten()
    }

    /// The class the code stands in by ownership (`ctx.owner.enclosingClass`): the class in whose parent's
    /// argument it stands directly, else the class of `this`.
    pub fn owner_class(&self) -> Option<ClassId> {
        self.ctor_context().or_else(|| self.this_class())
    }

    /// Whether the code stands in the constructor of `c`, directly or inside what an argument of one of its
    /// parents defines.
    pub fn in_ctor_of(&self, c: ClassId) -> bool {
        self.env.frames.iter().any(|f| matches!(f, Frame::Ctor(k) if *k == c))
    }

    pub fn innermost_class(&self) -> Option<ClassId> {
        self.env.frames.iter().rev().find_map(|f| match f {
            // In a parent's argument the instance under construction is the class's (`Frame::Ctor`).
            Frame::Class(c) | Frame::Ctor(c) => Some(*c),
            _ => None,
        })
    }

    /// Scala's harmonisation of the branches of an `if` or `match` and of vararg elements
    /// (dotty's `Applications.harmonizeWith`): when every type is a primitive numeric one and the
    /// branches that are not `Int` constants all have one class, the constants become that class;
    /// any other mix is left to the union. An `Int` constant is a branch of an `Int` constant type
    /// (`ConstantType(c)` with `c.tag == IntTag`, through a reference's `widenTermRefExpr`).
    pub fn harmonize_literals(&mut self, branches: &mut [(TExprId, TypeId)]) {
        // A plain call of a constant type still pending is its literal here, as scalac's typer
        // reads the constant type; one of `Int` stays a call.
        if self.attempts.pending_len() != 0 {
            for &(te, _) in branches.iter() {
                self.expand_constant_pending(te);
            }
        }
        let mut target = None;
        let mut has_literal = false;
        for &(te, ty) in branches.iter() {
            let ty = self.deref(ty);
            if self.int_constant(te, ty).is_some() {
                has_literal = true;
                continue;
            }
            let class = self.widen_lit(ty);
            let class = self.canon(class);
            if self.is_numeric(class).is_none() {
                return;
            }
            match target {
                Some(t) if t != class => return,
                _ => target = Some(class),
            }
        }
        let Some(t) = target.filter(|&t| has_literal && t != self.b.t_int) else { return };
        if matches!(self.is_numeric(t), Some(super::prims::R_BYTE | super::prims::R_SHORT)) {
            return;
        }
        // A constant the target cannot hold exactly leaves every branch as it is (`lossOfPrecision`).
        let float = t == self.b.t_float;
        for &(te, ty) in branches.iter() {
            let ty = self.deref(ty);
            if let Some(v) = self.int_constant(te, ty) {
                if float && (v as f32) as i32 != v || t == self.b.t_char && !(0..=u16::MAX as i32).contains(&v) {
                    return;
                }
            }
        }
        for (te, ty) in branches.iter_mut() {
            let at = self.deref(*ty);
            let Some(v) = self.int_constant(*te, at) else { continue };
            let lit = if t == self.b.t_long {
                TExpr::Long(v as i64)
            } else if t == self.b.t_double {
                TExpr::Double(v as f64)
            } else if t == self.b.t_float {
                TExpr::Double(v as f32 as f64)
            } else {
                TExpr::Char(v as u16)
            };
            // The literal node is rewritten; a constant of another shape (a constant `final val`'s
            // reference) is converted as dotty's `adapt` converts a constant to the target.
            match self.int_literal(*te) {
                Some((node, _)) => {
                    self.prog.exprs[node.idx()] = lit;
                    self.prog.set_type(node, t);
                }
                None => *te = self.adapt(*te, self.b.t_int, t, Span::default()),
            }
            *ty = t;
        }
    }

    /// The value of a branch of type `ty` that harmonisation reads as an `Int` constant.
    fn int_constant(&self, _te: TExprId, ty: TypeId) -> Option<i32> {
        match self.types.get(ty) {
            Type::Lit(l) => match self.types.lit_val(l) {
                LitVal::Int(v) => Some(v),
                _ => None,
            },
            _ => None,
        }
    }

    /// The pending call of a constant type that `te` is, negates or ends as a block, expanded.
    fn expand_constant_pending(&mut self, te: TExprId) {
        let call = match self.prog.expr(te) {
            TExpr::Unary(_, inner) => inner,
            TExpr::Block(_, result) => return self.expand_constant_pending(result),
            _ => te,
        };
        if self.pending_type(call).and_then(|t| self.fold_type(t)).is_some() {
            self.expand_pending_in(&[call]);
        }
    }

    /// The node to rewrite and the value of an `Int` literal, also negated or ending a block.
    fn int_literal(&self, te: TExprId) -> Option<(TExprId, i32)> {
        match self.prog.expr(te) {
            TExpr::Int(v) => Some((te, v)),
            TExpr::Unary(UnOp::IntNeg, inner) => match self.prog.expr(inner) {
                TExpr::Int(v) => Some((te, v.wrapping_neg())),
                _ => None,
            },
            TExpr::Block(_, result) => self.int_literal(result),
            _ => None,
        }
    }

    /// Vararg elements typed against the open variable `pty` harmonise like branches; the bounds
    /// the `Int` constants recorded (from `lower_mark` on) then stand for the class they became.
    pub fn harmonize_varargs(&mut self, items: &[TExprId], pty: TypeId, lower_mark: usize) {
        let open = self.deref(pty);
        let Type::Var(v) = self.types.get(open) else { return };
        // Every numeric element left a pending widening; anything else rules harmonisation out.
        let pending = |t: &Self, te: TExprId| t.pending_widenings.iter().rev().find(|&&(e, _, _)| e == te).copied();
        if items.iter().any(|&te| pending(self, te).is_none()) {
            return;
        }
        let mut branches: Vec<(TExprId, TypeId)> =
            items.iter().map(|&te| (te, pending(self, te).map_or(ERROR, |(_, actual, _)| actual))).collect();
        let before: Vec<TypeId> = branches.iter().map(|&(_, ty)| ty).collect();
        self.harmonize_literals(&mut branches);
        for (&(te, ty), &old) in branches.iter().zip(&before) {
            if ty == old {
                continue;
            }
            if let Some(entry) = self.pending_widenings.iter_mut().rev().find(|(e, _, _)| *e == te) {
                if entry.1 == old {
                    entry.1 = ty;
                    for l in self.tvars[v].lower[lower_mark..].iter_mut() {
                        if *l == old {
                            *l = ty;
                        }
                    }
                }
            }
        }
    }

    fn type_assign(&mut self, lhs: ExprId, rhs: ExprId, span: Span) -> (TExprId, TypeId) {
        let ast = self.cur_ast();
        if let Expr::Apply(f, args) = ast.expr(lhs) {
            let (tf, fty) = self.type_expr(f, None);
            let mut items: Vec<ArgSrc> = ast.expr_list(args).iter().map(|&a| ArgSrc::Ast(a)).collect();
            items.push(ArgSrc::Ast(rhs));
            let lists = vec![ArgList { args: items, using: false, span, fun: ArgList::NO_FUN }];
            return self.apply_member(tf, fty, names::UPDATE, None, lists, span, None);
        }
        let (tl, lty) = match ast.expr(lhs) {
            Expr::Select(q, name) => match self.select_for_assignment(lhs, q, name, rhs, span) {
                Ok(setter_call) => return setter_call,
                Err(selected) => selected,
            },
            Expr::Ident(name) => {
                // The target of an assignment, no use of it, for the unused-definitions check.
                let defs = self.unused.defs_on();
                let outer = if defs { self.unused.assign_target.replace(lhs) } else { None };
                let typed = self.type_expr(lhs, None);
                if defs {
                    self.unused.assign_target = outer;
                }
                if let Some(setter_call) = self.unqualified_setter_call(typed.0, name, rhs, span) {
                    return setter_call;
                }
                typed
            }
            _ => self.type_expr(lhs, None),
        };
        // A `var` of the block written across a trait a class owns: the setter of the proxy the
        // class of the block holds (`proxies.rs`), in a program that has one.
        if self.prog.has_block_class_traits() {
            if let TExpr::CallMethod(recv, g, _) = self.prog.expr(tl) {
                if let Some(&super::HeldOf::Get(v)) = self.held_proxy_of.get(&g) {
                    if self.syms.sym(v).kind == SymKind::Var {
                        let Owner::Class(r) = self.syms.sym(g).owner else { unreachable!("a proxy is a member") };
                        let ty = self.sig_of(v).ret;
                        let tr = self.check_expr(rhs, ty);
                        return (self.held_write(r, v, recv, tr), self.b.t_unit);
                    }
                }
            }
        }
        // `dynamic.name = v` writes the property.
        if let TExpr::JsSelect(..) = self.prog.expr(tl) {
            let tr = self.check_expr(rhs, ANY);
            return (self.prog.add(TExpr::Assign(tl, tr)), self.b.t_unit);
        }
        let (target, field_of) = match self.prog.expr(tl) {
            TExpr::Local(s) | TExpr::Static(s) => (Some(s), None),
            TExpr::Field(recv, s) => (Some(s), Some(recv)),
            _ => (None, None),
        };
        match target {
            Some(s) if self.syms.sym(s).kind == SymKind::Var => {
                if let Some(recv) = field_of {
                    self.note_private_selection(s, recv, true);
                }
            }
            Some(s) => {
                let msg = format!("reassignment to val {}", self.name_str(self.syms.sym(s).name));
                self.error(span, msg);
            }
            // An erroneous target was reported where it was typed (`Typer.typedAssign` of an error tree,
            // whose type is the error's).
            None if lty == ERROR => {
                let tr = self.check_expr(rhs, ERROR);
                return (self.assignment(tl, tr), ERROR);
            }
            None => self.error(span, "this expression cannot be assigned to"),
        }
        let tr = self.check_expr(rhs, lty);
        (self.assignment(tl, tr), self.b.t_unit)
    }

    /// `[T] => (x: A) => body`: the lambda typed under its own type parameters, of the bounds
    /// it writes, against the function type an expected polymorphic function type gives,
    /// renamed to them, which gives the parameters' and the result's types alone (dotty's
    /// `typedPolyFunctionValue`, `makeClosure(tparams, ..)`); the expected type's bounds are
    /// what the literal's type conforms to. Its value is the lambda's, as the type erases to
    /// the function type.
    fn type_poly_lambda(&mut self, e: ExprId, tparams: ListRef, lambda: ExprId, span: Span, expected: Option<TypeId>) -> (TExprId, TypeId) {
        let names: Vec<Name> = self.cur_ast().name_lists[tparams.range()].to_vec();
        let bounds = self.cur_ast().poly_lambda_bounds.iter().find(|(l, _)| *l == e).map(|&(_, bl)| bl);
        // Its binders' annotations before they exist (`annotContext` of the closure's `$anonfun`'s parameters).
        if !self.cur_ast().notes.binder_annots.is_empty() {
            self.binder_annotations(ast::BinderClause::PolyLiteral(e));
        }
        let (ids, ps) = self.poly_params(&names, bounds, ast::BinderClause::PolyLiteral(e));
        if self.index.is_some() {
            self.index_poly_tparams(span, &names, &ids);
        }
        let exp_fun = expected.and_then(|e| {
            let e = self.deref(e);
            let (qs, fun) = self.poly_binders(e)?;
            if qs.len() != ps.len() {
                return None;
            }
            let renaming: Subst = qs.iter().zip(&ps).map(|(&q, &p)| (q, p)).collect();
            Some(self.types.subst(fun, &renaming))
        });
        let outer = std::mem::replace(&mut self.poly_literal_fun, exp_fun);
        let (te, fun_ty) = match self.cur_ast().expr(lambda) {
            Expr::Lambda(params, body) => self.type_lambda(params, body, span, exp_fun),
            _ => self.type_expr(lambda, exp_fun),
        };
        self.poly_literal_fun = outer;
        self.env.frames.pop();
        let fun_ty = self.solve_in(fun_ty);
        // The literal's `apply` takes its own parameters, with their names (dotty's
        // `Typer.typedPolyFunctionValue`).
        let fun_ty = match self.prog.expr(te) {
            TExpr::Lambda(pl, _) => {
                let syms = self.prog.sym_list(pl).to_vec();
                self.literal_apply(fun_ty, &syms, span)
            }
            _ => fun_ty,
        };
        (te, self.poly_type(&ps, fun_ty))
    }

    fn type_lambda(
        &mut self,
        params: ListRef,
        body: ExprId,
        span: Span,
        expected: Option<TypeId>,
    ) -> (TExprId, TypeId) {
        let ast = self.cur_ast();
        let lps: Vec<ast::LambdaParam> = ast.lambda_params[params.range()].to_vec();
        let contextual = !lps.is_empty() && lps.iter().all(|p| p.contextual);
        if contextual {
            return self.type_context_lambda(&lps, body, span, expected);
        }
        let expected = expected.map(|t| self.function_bound(t, lps.len()));
        if let Some(exp) = expected {
            self.check_curried_dependent(exp, span);
        }
        let named_any = expected.and_then(|t| self.named_function(t)).filter(|f| !f.ctx);
        let named_takes_cases = named_any.as_ref().map_or(false, |f| lps.len() == 1 && lps[0].cases && f.params.len() > 1);
        let named = named_any.filter(|f| f.params.len() == lps.len() || named_takes_cases);
        if let (Some(exp), None) = (expected, &named) {
            if let Some((trait_ty, method, sig, subst)) = self.sam_method(exp, lps.len()) {
                return self.sam_lambda(trait_ty, method, sig, subst, &lps, body, span);
            }
        }
        // A partial function of a tuple takes a lambda of the tuple's elements too, whose
        // parameters are bound from the one tuple parameter, as scalac's desugaring does.
        let exp_partial = expected
            .and_then(|t| self.as_partial_function(t))
            .filter(|&(a, _)| lps.len() == 1 || self.tuple_arity(a) == Some(lps.len()));
        let mut exp_fn = match exp_partial {
            Some((a, b)) => Some((vec![a], b)),
            None => expected.and_then(|t| self.expected_function(t, lps.len())),
        };
        self.push_scope();

        // `case (a, b) => ...` where a function of several parameters is expected: the
        // parameters are packed into the tuple that the cases match on.
        let expected_arity = exp_fn.as_ref().map_or(0, |(p, _)| p.len());
        // dotty's `makeCaseLambda` with `nparams`: the parameters `x$1, .., x$n`, which the
        // cases see, and the match on their tuple, which no name of the program reaches.
        if lps.len() == 1 && lps[0].cases && expected_arity > 1 {
            let ptys: Vec<TypeId> = exp_fn.as_ref().unwrap().0.clone();
            let ptys: Vec<TypeId> = ptys.iter().map(|&t| self.solve_if_var(t)).collect();
            let mut params = Vec::with_capacity(ptys.len());
            let mut refs = Vec::with_capacity(ptys.len());
            for (i, &t) in ptys.iter().enumerate() {
                let name = if i == 0 { names::CASE_PARAM } else { self.interner.intern(&format!("x${}", i + 1)) };
                let s = self.new_local(name, SymKind::Val, t, span);
                self.bind_local(name, s);
                params.push(s);
                refs.push(self.prog.add(TExpr::Local(s)));
            }
            let tuple_ty = self.tuple_type(&ptys);
            let tuple_sym = self.fresh_local("cases", tuple_ty, span);
            if let Expr::Match(scrutinee, _) = ast.expr(body) {
                let te = self.prog.add(TExpr::Local(tuple_sym));
                self.prog.set_type(te, tuple_ty);
                self.case_scrutinee = Some((scrutinee, te, tuple_ty));
            }
            if let (Some(f), Some(fun)) = (named.as_ref().filter(|f| f.params.len() == params.len()), exp_fn.as_mut()) {
                let paths: Vec<TypeId> = params.iter().map(|&s| self.types.mk(Type::Term(s))).collect();
                fun.1 = self.instantiate_named(f, &paths);
            }
            let ret_expected = exp_fn.as_ref().and_then(|&(_, r)| self.concrete_expected(Some(r)));
            if let Some(r) = ret_expected {
                self.lambda_results.insert((self.env.file.0, span.start, span.end), r);
            }
            let mut body_own = None;
            let body_mark = self.tvars.len();
            let (tb, bty) = match ret_expected {
                Some(r) => {
                    let (tb, own) = self.check_expr_own(body, r);
                    body_own = Some(own);
                    (tb, r)
                }
                None => {
                    let ret = exp_fn.as_ref().map(|&(_, r)| r);
                    let (tb, bty) = self.type_expr(body, ret);
                    let body_span = self.cur_ast().expr_span(body);
                    let adapted = self.adapt_open_body(tb, bty, ret, Some(body), body_span);
                    self.refuse_method_value_dropped(body, tb, bty, adapted.1);
                    adapted
                }
            };
            let bty = self.lambda_body_closed(body_mark, bty, body_own, exp_fn.as_ref().map(|&(_, r)| r), &params, span);
            self.case_scrutinee = None;
            self.pop_scope();
            let class = self.tuple_class(ptys.len());
            let packed = match (ptys.len() > 22).then(|| self.tuple_xxl_value(&refs, span)).flatten() {
                Some(te) => te,
                None => {
                    let l = self.prog.list(&refs);
                    self.prog.add(TExpr::New(class, l))
                }
            };
            if self.capturing() && ptys.len() <= 22 {
                self.capture_targs(packed, &ptys);
            }
            let stmts = self.prog.stmts.push_slice(&[TStmt::Val(tuple_sym, packed)]);
            let block = self.prog.add(TExpr::Block(stmts, tb));
            let ty = self.closure_type(false, &params, &ptys, bty, span);
            let pl = self.prog.syms(&params);
            let lambda = self.prog.add(TExpr::Lambda(pl, block));
            self.note_erroneous_lambda(lambda, body_own);
            return (lambda, ty);
        }
        // `pairs.map((a, b) => ...)`: a single tuple parameter is destructured.
        let mut untupled: Option<(SymId, ClassId)> = None;
        let mut param_tys: Vec<TypeId> = Vec::with_capacity(lps.len());
        let mut fn_param_tys: Vec<TypeId> = Vec::new();
        if let Some((ptys, _)) = &exp_fn {
            if ptys.len() == 1 && lps.len() > 1 {
                // The one formal's lower bound, fully defined from below where it is a variable
                // bounded there (`Typer.typedFunctionValue`: `protoFormals.head.loBound`,
                // `Applications.ptIsCorrectProduct`'s `isFullyDefined(formal, ForceDegree.flipBottom)`):
                // cats-mtl's `allow: body .rescue: (code, msg) =>`, whose `E` the body bounds below by
                // `(Int, String)` through a contravariant `Raise[F, E]`.
                let formal = self.deref(ptys[0]);
                let pt = match self.types.get(formal) {
                    Type::Var(_) => self.lambda_param_type(ptys[0]),
                    _ => self.solve_if_var(ptys[0]),
                };
                if let Type::Class(c, args) = self.types.get(pt) {
                    let elems = self.types.items(args).to_vec();
                    if self.is_tuple_class(c) && elems.len() == lps.len() {
                        if let Some(tys) = self.untupled_param_types(ast, &lps, &elems) {
                            let tuple_sym = self.fresh_local("t", pt, span);
                            untupled = Some((tuple_sym, c));
                            param_tys = tys;
                            fn_param_tys = vec![pt];
                        }
                    }
                }
            }
        }
        // Parameters that do not take the tuple's elements make a function of several.
        let exp_partial = exp_partial.filter(|_| lps.len() == 1 || untupled.is_some());
        if untupled.is_none() {
            // The callee the body applies to the parameters, found for the first parameter that
            // asks (dotty's lazy `calleeType`).
            let mut callee: Option<Option<(ExprId, Vec<usize>)>> = None;
            for (i, lp) in lps.iter().enumerate() {
                let ty = match lp.ty {
                    // A library body's lambda typed `(fa: => F[Unit]) => ..` takes a thunk.
                    Some(t) => {
                        let declared = match ast.ty(t) {
                            crate::ast::TyExpr::ByName(inner) => {
                                let inner = self.resolve_type(inner);
                                self.by_name_type(inner)
                            }
                            _ => self.resolve_type(t),
                        };
                        let offered = exp_fn.as_ref().filter(|(p, _)| p.len() == lps.len()).map(|(p, _)| p[i]);
                        match offered {
                            Some(p) if self.in_converted_body() && ast.inferred_types.binary_search(&t.0).is_ok() && !self.admits(p, declared) => self.lambda_param_type(p),
                            _ => declared,
                        }
                    }
                    None => match exp_fn.as_ref().and_then(|(p, _)| p.get(i).copied()) {
                        Some(t) if exp_fn.as_ref().map_or(false, |(p, _)| p.len() == lps.len()) => {
                            // A formal that is an open variable nothing bounds below is not known
                            // (`isFullyDefined(formal, forceDegree)` fails on it): the callee's
                            // parameter bounds it above first (`inferredFromTarget`'s `formal <:<
                            // target`), and its maximization then gives that type (`flipBottom`).
                            // A by-name parameter is no type the formal is below.
                            if self.unbounded_below(t) {
                                // A repeated parameter the lambda's parameter is spread into does
                                // not make it a sequence: dotty's variable there is the repeated
                                // type itself (the function is `T* => R` and takes elements),
                                // which no function type here stands for. Its sequence is given
                                // only against a bound it does not conform to, where the two meet
                                // in a type no argument has, as dotty's `Array[T] & T*`.
                                let target = self.callee_formal(&mut callee, body, &lps, i, true).filter(|f| !f.by_name);
                                if let Some(target) = target.filter(|f| !(f.spread && self.within_upper_bounds(t, f.ty))) {
                                    let mark = self.snapshot();
                                    if !self.is_sub(t, target.ty) {
                                        self.rollback(&mark);
                                    }
                                }
                            }
                            self.lambda_param_type(t)
                        }
                        _ => match self.callee_formal(&mut callee, body, &lps, i, false).map(|f| f.ty) {
                            Some(t) => t,
                            None => {
                                self.error_unless_unknown(lp.span, "missing parameter type".to_string(), &expected.into_iter().collect::<Vec<_>>());
                                ERROR
                            }
                        },
                    },
                };
                param_tys.push(ty);
            }
            fn_param_tys = param_tys.clone();
        }
        let mut syms = Vec::with_capacity(lps.len());
        for (lp, &ty) in lps.iter().zip(&param_tys) {
            // A by-name parameter `=> A` of the function type is a thunk the body evaluates
            // where it reads the parameter.
            let by_name = self.by_name_arg(ty);
            let ty = by_name.unwrap_or(ty);
            // The body sees the parameter's wildcards captured; the function type keeps them.
            let captured = self.capture_wildcards(ty);
            let sym = self.new_local(lp.name, SymKind::Val, captured, lp.span);
            if by_name.is_some() {
                self.syms.sym_mut(sym).by_name = true;
            }
            self.bind_local(lp.name, sym);
            if lp.implicit {
                self.bind_given(sym);
            }
            syms.push(sym);
        }
        // Expected to name its parameters, the result names the lambda's own.
        if let (Some(f), Some(fun), None) = (named.as_ref().filter(|f| f.binders.len() == syms.len()), exp_fn.as_mut(), untupled) {
            let paths: Vec<TypeId> = syms.iter().map(|&s| self.types.mk(Type::Term(s))).collect();
            fun.1 = self.instantiate_named(f, &paths);
        }
        let ret_expected = exp_fn.as_ref().and_then(|&(_, r)| self.concrete_expected(Some(r)));
        if let Some(r) = ret_expected {
            self.lambda_results.insert((self.env.file.0, span.start, span.end), r);
        }
        // The cases of a partial function literal: `{ case ... }` or `x => x match { case ... }`.
        // A lambda whose body is a match, under an expected partial function, is one: its
        // cases decide `isDefinedAt`, whatever the scrutinee (`x => (x.a, x.b) match { .. }`
        // given to `collect`), as scalac's `ExpandSAMs` makes it.
        let shape = match exp_partial {
            Some(_) => self.partial_body(ast, body, untupled.is_some(), span),
            None => PartialBody::Other,
        };
        let matches_param = shape == PartialBody::Match;
        self.partial_match = matches_param;
        let match_mark = self.deferred_matches.len();
        let mut body_own = None;
        let outer_branches = match shape {
            PartialBody::BlockMatch(..) => Some(self.branch_types.replace(FxMap::default())),
            _ => None,
        };
        let body_mark = self.tvars.len();
        let (mut tb, bty) = match ret_expected {
            Some(r) => {
                let (tb, own) = self.check_expr_own(body, r);
                body_own = Some(own);
                (tb, r)
            }
            None => {
                let ret = exp_fn.as_ref().map(|&(_, r)| r);
                let (tb, bty) = self.type_expr(body, ret);
                let (tb, bty) = self.apply_context_to_open_result(body, tb, bty, ret);
                let body_span = self.cur_ast().expr_span(body);
                let adapted = self.adapt_open_body(tb, bty, ret, Some(body), body_span);
                self.refuse_method_value_dropped(body, tb, bty, adapted.1);
                adapted
            }
        };
        // The parameters, the untupled one's tuple among them.
        let joined: Vec<SymId>;
        let params: &[SymId] = match untupled {
            Some((tuple_sym, _)) => {
                joined = syms.iter().copied().chain([tuple_sym]).collect();
                &joined
            }
            None => &syms,
        };
        let bty = self.lambda_body_closed(body_mark, bty, body_own, exp_fn.as_ref().map(|&(_, r)| r), params, span);
        self.pop_scope();
        let branches = match outer_branches {
            Some(outer) => std::mem::replace(&mut self.branch_types, outer),
            None => None,
        };
        if let PartialBody::BlockMatch(m, _) = shape {
            // The typed match: the body of a lambda of a tuple's elements, which binds them
            // around it below, or the result of the block.
            let typed = match (untupled, self.prog.expr(tb)) {
                (Some(_), _) => tb,
                (None, TExpr::Block(_, r)) => r,
                _ => tb,
            };
            // The lambda's own parameters are the closure's, outside the block; those bound from
            // a tuple are the block's vals.
            let own = if untupled.is_some() { Vec::new() } else { syms.clone() };
            let locals = BlockLocals { outer: span, inner: ast.expr_span(m), own };
            let branches = branches.unwrap_or_default();
            if matches!(self.prog.expr(typed), TExpr::Match(..)) && !self.result_leaks(ast, m, typed, &locals, &branches) {
                self.match_not_partial(m, match_mark);
            }
        }
        let lambda_params = match untupled {
            Some((tuple_sym, class)) => {
                let fields: Vec<SymId> = self.syms.class(class).ctor_syms.concat();
                let elems: Vec<TypeId> = match self.types.get(fn_param_tys[0]) {
                    Type::Class(_, args) => self.types.items(args).to_vec(),
                    _ => Vec::new(),
                };
                let mut stmts = Vec::with_capacity(syms.len());
                for (i, &s) in syms.iter().enumerate() {
                    let t = self.prog.add(TExpr::Local(tuple_sym));
                    let f = self.tuple_element(t, &fields, &elems, i, span);
                    stmts.push(TStmt::Val(s, f));
                }
                let l = self.prog.stmts.push_slice(&stmts);
                tb = self.prog.add(TExpr::Block(l, tb));
                vec![tuple_sym]
            }
            None => syms,
        };
        // An untupled body binds its parameters before anything else, so that the partial
        // function is defined everywhere and a `match` in the body throws, as under scalac.
        if exp_partial.is_some() {
            return self.partial_function_literal(lambda_params[0], fn_param_tys[0], tb, bty, matches_param, span);
        }
        let ty = match untupled {
            Some(_) => self.fun_type(&fn_param_tys, bty),
            None => self.closure_type(false, &lambda_params, &fn_param_tys, bty, span),
        };
        let l = self.prog.syms(&lambda_params);
        let lambda = self.prog.add(TExpr::Lambda(l, tb));
        self.note_erroneous_lambda(lambda, body_own);
        (lambda, ty)
    }

    /// `(x: A) ?=> body`: a context function literal, its parameters givens inside the body.
    fn type_context_lambda(&mut self, lps: &[ast::LambdaParam], body: ExprId, span: Span, expected: Option<TypeId>) -> (TExprId, TypeId) {
        let mut exp_fn = expected.and_then(|t| self.as_context_function(t)).filter(|(p, _)| p.len() == lps.len());
        if let Some(exp) = expected {
            self.check_curried_dependent(exp, span);
        }
        let named = expected.and_then(|t| self.named_function(t)).filter(|f| f.ctx && f.params.len() == lps.len());
        self.push_scope();
        let mut syms = Vec::with_capacity(lps.len());
        let mut param_tys = Vec::with_capacity(lps.len());
        for (i, lp) in lps.iter().enumerate() {
            let ty = match lp.ty {
                Some(t) => self.resolve_type(t),
                None => match exp_fn.as_ref().map(|(p, _)| p[i]) {
                    Some(t) => self.lambda_param_type(t),
                    None => {
                        self.error_unless_unknown(lp.span, "missing parameter type".to_string(), &expected.into_iter().collect::<Vec<_>>());
                        ERROR
                    }
                },
            };
            let sym = self.new_local(lp.name, SymKind::Val, ty, lp.span);
            self.bind_local(lp.name, sym);
            self.bind_given(sym);
            syms.push(sym);
            param_tys.push(ty);
        }
        if let (Some(f), Some(fun)) = (&named, exp_fn.as_mut()) {
            let paths: Vec<TypeId> = syms.iter().map(|&s| self.types.mk(Type::Term(s))).collect();
            fun.1 = self.instantiate_named(f, &paths);
        }
        let ret_expected = exp_fn.as_ref().and_then(|&(_, r)| self.concrete_expected(Some(r)));
        let mut body_own = None;
        let body_mark = self.tvars.len();
        let (tb, bty) = match ret_expected {
            Some(r) => {
                let (tb, own) = self.check_expr_own(body, r);
                body_own = Some(own);
                (tb, r)
            }
            None => {
                let ret = exp_fn.as_ref().map(|&(_, r)| r);
                let (tb, bty) = self.type_expr(body, ret);
                let (tb, bty) = self.apply_context_to_open_result(body, tb, bty, ret);
                let body_span = self.cur_ast().expr_span(body);
                let adapted = self.adapt_open_body(tb, bty, ret, Some(body), body_span);
                self.refuse_method_value_dropped(body, tb, bty, adapted.1);
                adapted
            }
        };
        let bty = self.lambda_body_closed(body_mark, bty, body_own, exp_fn.as_ref().map(|&(_, r)| r), &syms, span);
        self.pop_scope();
        let ty = self.closure_type(true, &syms, &param_tys, bty, span);
        let l = self.prog.syms(&syms);
        let lambda = self.prog.add(TExpr::Lambda(l, tb));
        self.note_erroneous_lambda(lambda, body_own);
        (lambda, ty)
    }

    /// A lambda's body, written or a for-comprehension's, typed against `ret`, the open result its
    /// expected function type gives or none, adapted to it before the closure is made, as dotty's
    /// closure's right-hand side is adapted to its result type tree (`Typer.adapt`: a numeric
    /// widening, a discarded value, the view into the variable's bounds; `widen_lambda_result`);
    /// given no result, its unions are widened as an inferred result's are.
    pub(in crate::typer) fn adapt_open_body(&mut self, tb: TExprId, bty: TypeId, ret: Option<TypeId>, written: Option<ExprId>, body_span: Span) -> (TExprId, TypeId) {
        let (tb, bty) = self.widen_lambda_result(tb, bty, ret, written, body_span);
        if ret.is_some() {
            return (tb, bty);
        }
        let bty = self.widen_unions(bty);
        (tb, self.inferred_module_ref(bty))
    }

    /// The body of a lambda whose expected function type gave the result `ret`, of type `bty`,
    /// typed (its variables made from `mark` on): a contextual result leaves them open for the
    /// trees around but for those naming the lambda's `params` (`settle_param_vars`), and the
    /// body's type with the parameters avoided has to conform to it (`check_hygienic`); a wholly
    /// inferred lambda's are instantiated (`define_body_vars`).
    /// `own` is the body's own type where it was checked against a result given, `bty` that result.
    pub(in crate::typer) fn lambda_body_closed(&mut self, mark: usize, bty: TypeId, own: Option<TypeId>, ret: Option<TypeId>, params: &[SymId], span: Span) -> TypeId {
        match ret.filter(|_| self.contextual_result(ret)) {
            Some(r) => {
                let bty = self.settle_param_vars(mark, bty, params);
                self.check_hygienic(mark, own.unwrap_or(bty), r, params, span);
                bty
            }
            None => self.define_body_vars(mark, bty),
        }
    }

    /// Whether a lambda whose expected function type has the result `ret` takes that result as
    /// its own, open or not: dotty's closure is an anonymous method whose result type tree is
    /// the expected function's result (`Typer.decomposeProtoFunction`), which, not fully defined,
    /// types the body against it and constrains it from below (`Namer.valOrDefDefSig`'s `ANON_FUN`
    /// case): the variables the body holds nonvariantly stay open for the trees around. A lambda
    /// given no result (no function type expected, or a wildcard's, an overloaded call's argument
    /// typed ahead) is wholly inferred, its result fully defined (`inferredResultType`), and so is
    /// one given a fully defined result here, whose body's variables nothing outside it reaches.
    pub(super) fn contextual_result(&mut self, ret: Option<TypeId>) -> bool {
        let Some(r) = ret else { return false };
        if !self.types.has_vars(r) {
            return false;
        }
        let head = self.deref(r);
        if let Type::Var(v) = self.types.get(head) {
            return !self.wildcard_results.contains(&v);
        }
        let z = self.zonk(r);
        self.types.has_vars(z)
    }

    /// A lambda's body of a context function type, typed against no result type or an open
    /// variable, applied to the givens in scope: dotty types the body against the variable, or
    /// the wildcard of the closure's inferred result, and its `adaptNoArgsOther` inserts the
    /// `apply` where the expected type is no context function's, which a variable is when the
    /// upper bound its constraint has is none (`Definitions.asContextFunctionType` reads its
    /// `hiBound`).
    fn apply_context_to_open_result(&mut self, e: ExprId, te: TExprId, ty: TypeId, ret: Option<TypeId>) -> (TExprId, TypeId) {
        // Most bodies have a class's type that is no context function, told apart first, as
        // `apply_inferred_context` tells them apart, before the variable's bounds are read.
        if let Type::Class(c, _) = self.types.get(ty) {
            if !self.is_context_function_class(c) {
                return (te, ty);
            }
        }
        if let Some(r) = ret {
            let head = self.deref(r);
            let Type::Var(v) = self.types.get(head) else { return (te, ty) };
            for i in 0..self.tvars[v].upper.len() {
                let u = self.tvars[v].upper[i];
                if self.as_context_function(u).is_some() {
                    return (te, ty);
                }
            }
        }
        self.apply_inferred_context(e, te, ty)
    }

    /// The result of a lambda typed against an open variable widens to the numeric upper bound
    /// that the expected type put on the variable, as an argument would: `o.map(_.value)` for an
    /// `Option[Long]` maps an `Int` field to a `Long`; and converts into a class bound the
    /// variable has, as scalac adapts the body: `one(x => "s")` against a `Shown`.
    /// `written` is the expression `te` was typed from, where it was written so.
    pub(in crate::typer) fn widen_lambda_result(&mut self, te: TExprId, ty: TypeId, expected: Option<TypeId>, written: Option<ExprId>, span: Span) -> (TExprId, TypeId) {
        // The closure's result is the body's primitive type: an erased result is unboxed there,
        // as its method's (`(x: String): Int`) is.
        let Some(exp) = expected else { return (self.unbox_erased(te, ty), ty) };
        let head = self.deref(exp);
        let Type::Var(v) = self.types.get(head) else { return self.convert_lambda_result(te, ty, exp, span) };
        let act = self.deref(ty);
        let act = self.widen_lit(act);
        let mark = self.snapshot();
        // The body is adapted to the expected result (`typedFunctionValue`: the closure's result
        // type tree is the expected `?B`, the body typed against it): a stable path's type is
        // compared as the path's, and the bound an alias at its head records stays, as the
        // `TermRef` bound does (`xs.map(c => c)` over a `List[GamePhase]` keeps the alias).
        let path = self.is_stable_path(te);
        let alias_head = matches!(self.types.get(act), Type::Union(_, _, UnionKind::Named) | Type::Alias(..));
        self.alias_bound_as_path = path;
        let fits = self.is_sub(ty, exp);
        if !(fits && path && alias_head) {
            self.rollback(&mark);
        }
        if fits {
            if !self.jvm && self.is_primitive_type_id(act) && self.is_erased_result(te) {
                *self.expr_marks.entry(te).or_default() |= super::MARK_ERASED_SOLVED;
                self.pending_widenings.push((te, act, exp));
            }
            return (te, ty);
        }
        if self.is_numeric(act).is_some() {
            if let Some(widened) = self.widen_to_bound(te, act, v, exp) {
                return (widened, self.numeric_upper_bound(v, true).unwrap_or(ty));
            }
        }
        if let Some(converted) = self.convert_to_var_bound_typed(te, ty, v, exp, span) {
            return converted;
        }
        // An `if`, a `match` or a `try` had each branch adapted against the variable, as the reference adapts
        // each branch against `?B` and never the construct again: one that does not fit holds a branch that was
        // not recovered.
        if written.is_some_and(|w| self.written_branches(w)) {
            return (te, ty);
        }
        // Nothing recovers it: the value stays as typed, its mismatch told where its type meets the variable
        // later (the lambda's function type, the branches' join).
        self.recover_to_instance(te, ty, exp, span).unwrap_or((te, ty))
    }

    /// Whether the written `e`, through its parentheses and the blocks it ends, is an `if` with an `else`, a
    /// `match` or a `try`: a value whose branches were adapted one by one (`branch_to_var_bound`).
    fn written_branches(&self, e: ExprId) -> bool {
        let e = self.result_expr(e);
        matches!(self.cur_ast().expr(e), Expr::If(_, _, Some(_)) | Expr::Match(..) | Expr::Try(_))
    }

    /// `adaptToSubType`'s `recover` for a value that does not conform to an expected type that is an open
    /// variable, where neither a constant's conversion nor a view applied: the value's type, then the variable,
    /// is defined further (`canDefineFurther`: the whole type or nothing) and the value adapted again against
    /// what the variable now is: an instance that is `Unit` takes the `Unit` adaptation whole (the value
    /// evaluated and dropped, the discard's warning, the refusal of a function value the typer made), a
    /// numeric one the widening, any other a conformance or a view. A value that does not fit the instance is
    /// not recovered: the variable stays as it was and the value as typed (`None`).
    fn recover_to_instance(&mut self, te: TExprId, ty: TypeId, exp: TypeId, span: Span) -> Option<(TExprId, TypeId)> {
        let m = self.attempt();
        if !(self.can_define_further(ty) || self.can_define_further(exp)) {
            self.retract(m);
            return None;
        }
        let ty = self.zonk(ty);
        let instance = self.zonk(exp);
        let adapted = self.adapt_typed(te, ty, instance, span);
        self.kept_if_recovered(m, adapted, instance)
    }

    /// The adaptation of a value against the instance of its variable, begun at `m`, stands where it recovered the
    /// value: an instance that is `Unit` always (the value dropped, what that adaptation refuses told; `Unit` as
    /// `adapt_typed` reads it, so that an abstract type `Unit` bounds is none), any other where it told no error.
    /// Otherwise it is retracted, and the value's mismatch is told where its type meets the variable later, as
    /// where no recovery was tried.
    fn kept_if_recovered(&mut self, m: super::state::Mark, adapted: (TExprId, TypeId), instance: TypeId) -> Option<(TExprId, TypeId)> {
        if self.deref_canonical(instance) != self.b.t_unit && self.attempt_failed(&m) {
            self.retract(m);
            return None;
        }
        self.close(m);
        Some(adapted)
    }

    /// The body of an eta-expansion converted to the result type a function type expects
    /// (`val g: String => Node = show` for a `show(a: String): String` beside a conversion to
    /// `Node`), as scalac types the expansion's body against it.
    fn convert_lambda_result(&mut self, te: TExprId, ty: TypeId, exp: TypeId, span: Span) -> (TExprId, TypeId) {
        let mark = self.snapshot();
        let fits = self.is_sub(ty, exp);
        self.rollback(&mark);
        if fits || self.types.has_vars(exp) {
            return (te, ty);
        }
        // A function type with a `Unit` result discards the value (`attach(runner.receive _)`
        // where a `String => Unit` is expected of a method answering an `Option`).
        let unit = self.b.t_unit;
        if self.dealias_canonical(exp) == unit {
            return (self.adapt(te, ty, unit, span), unit);
        }
        match self.convert_to_typed(te, ty, exp, span, false) {
            Some(converted) => converted,
            None => (te, ty),
        }
    }

    /// `newPartialFunction((x, default) => ..., x => ...)`: the cases with `default(x)` as the
    /// last resort, and the patterns and guards of the same cases without their bodies.
    fn partial_function_literal(
        &mut self,
        param: SymId,
        param_ty: TypeId,
        body: TExprId,
        body_ty: TypeId,
        matches_param: bool,
        span: Span,
    ) -> (TExprId, TypeId) {
        let default_ty = self.fun_type(&[param_ty], body_ty);
        let default = self.fresh_local("d", default_ty, span);
        let yes = self.prog.add(TExpr::Bool(true));
        let mut inner = body;
        while let TExpr::Block(stmts, res) = self.prog.expr(inner) {
            if stmts.len != 0 {
                break;
            }
            inner = res;
        }
        let (total, defined) = match self.prog.expr(inner) {
            TExpr::Match(scrut, cases) if matches_param => {
                let cases: Vec<TCase> = self.prog.cases[cases.range()].to_vec();
                let wildcard = self.prog.add_pat(TPat::Wildcard);
                let arg = self.prog.add(TExpr::Local(param));
                let args = self.prog.list(&[arg]);
                let callee = self.prog.add(TExpr::Local(default));
                let fallback = self.prog.add(TExpr::CallClosure(callee, args));
                let mut total = cases.clone();
                total.push(TCase { pat: wildcard, guard: None, body: fallback });
                let no = self.prog.add(TExpr::Bool(false));
                let mut tests: Vec<TCase> = cases.iter().map(|c| TCase { body: yes, ..*c }).collect();
                tests.push(TCase { pat: wildcard, guard: None, body: no });
                let total = self.prog.cases.push_slice(&total);
                let tests = self.prog.cases.push_slice(&tests);
                let scrut_again = self.copy_expr(scrut);
                (self.prog.add(TExpr::Match(scrut, total)), self.prog.add(TExpr::Match(scrut_again, tests)))
            }
            _ => (body, yes),
        };
        let total_params = self.prog.syms(&[param, default]);
        let defined_params = self.prog.syms(&[param]);
        let apply_or_else = self.prog.add(TExpr::Lambda(total_params, total));
        let is_defined_at = self.prog.add(TExpr::Lambda(defined_params, defined));
        let args = self.prog.list(&[apply_or_else, is_defined_at]);
        let template = self.prog.add_str("$pf($0, $1)");
        let ty = match self.partial_function_class() {
            Some(c) => self.applied_class(c, &[param_ty, body_ty]),
            None => ERROR,
        };
        let te = self.prog.add(TExpr::Js(template, args));
        if self.capturing() {
            self.capture_form(te, Form::PartialFunction);
        }
        (te, ty)
    }

    /// The arity of the tuple type `t`, where it is one.
    fn tuple_arity(&mut self, t: TypeId) -> Option<usize> {
        let t = self.solve_if_var(t);
        match self.types.get(t) {
            Type::Class(c, args) if self.is_tuple_class(c) => Some(self.types.items(args).len()),
            _ => None,
        }
    }

    /// The parameter types of a lambda of a tuple's elements `elems`, or `None` where a declared
    /// one does not take its element (scalac's `ptIsCorrectProduct`): the declared type where
    /// there is one, the element's where there is none.
    fn untupled_param_types(&mut self, ast: &ast::Ast, lps: &[ast::LambdaParam], elems: &[TypeId]) -> Option<Vec<TypeId>> {
        let mut tys = Vec::with_capacity(elems.len());
        for (lp, &elem) in lps.iter().zip(elems) {
            let Some(t) = lp.ty else {
                tys.push(elem);
                continue;
            };
            let declared = self.resolve_type(t);
            // A library body's inferred type yields to the element, as in `type_lambda`.
            let inferred = self.in_converted_body() && ast.inferred_types.binary_search(&t.0).is_ok();
            if self.admits(elem, declared) {
                tys.push(declared);
            } else if inferred {
                tys.push(elem);
            } else {
                return None;
            }
        }
        Some(tys)
    }

    /// What the body of a lambda an expected partial function takes is to the partial function
    /// (dotc's `ExpandSAMs.partialFunRHS`): a match, in braces or not, whose cases are the
    /// function's; a block of statements that ends in a match, which is not; anything else.
    /// The lambda of a tuple's elements binds them in a block around its body
    /// (`desugar.makeTupledFunction`), so its match is such a match, and one in braces, a block
    /// in that block, neither: the braces the parser drops are read from the text between the
    /// body and the end of the lambda at `span`. So for a
    /// block whose last statement is a match in braces of its own (`{ val k = 1; { s match .. } }`),
    /// from the text before the match.
    fn partial_body(&self, ast: &ast::Ast, body: ExprId, untupled: bool, span: Span) -> PartialBody {
        if untupled {
            if !matches!(ast.expr(body), Expr::Match(..)) {
                return PartialBody::Other;
            }
            let text = &self.source(self.env.file).text;
            let mut at = ast.expr_span(body).end;
            loop {
                at = super::signature::skip_trivia(text, at, span.end);
                match text.as_bytes().get(at as usize) {
                    Some(b')') if at < span.end => at += 1,
                    Some(b'}') if at < span.end => return PartialBody::Other,
                    _ => return PartialBody::BlockMatch(body, body),
                }
            }
        }
        let mut e = body;
        loop {
            match ast.expr(e) {
                Expr::Match(..) => return PartialBody::Match,
                Expr::Block(stmts) => match ast.stmt_list(stmts) {
                    [Stmt::Expr(inner)] => e = *inner,
                    [.., Stmt::Expr(last)] if matches!(ast.expr(*last), Expr::Match(..)) => {
                        let text = &self.source(self.env.file).text;
                        return match braced_before(text, ast.expr_span(*last).start, ast.expr_span(e).start) {
                            true => PartialBody::Other,
                            false => PartialBody::BlockMatch(*last, e),
                        };
                    }
                    _ => return PartialBody::Other,
                },
                _ => return PartialBody::Other,
            }
        }
    }

    /// Whether the block a partial function's body is, ending in the match `a` (typed `e`), gets
    /// an ascription from dotty's `Typer.ensureNoLocalRefs`: its type names one of the block's
    /// definitions (`escapingRefs`), which `TypeOps.avoid` widens away, so that the block ends in
    /// no match and gets no E211 (`ExpandSAMs.partialFunRHS`). The type is the one dotty's
    /// `typedBlock` gives the result (`result_parts`), the parts of a join a part above them
    /// absorbs left out (`TypeComparer.lub`): `k` of a `val k` is its singleton, and so no part
    /// beside a `(2: Int)`, whose `Int` it is below.
    fn result_leaks(&mut self, ast: &ast::Ast, a: ExprId, e: TExprId, locals: &BlockLocals, branches: &FxMap<TExprId, Vec<TypeId>>) -> bool {
        let mut parts = Vec::new();
        self.result_parts(ast, a, e, None, locals, branches, &mut parts);
        let leaking: Vec<bool> = parts.iter().map(|&t| self.escapes_block(t, locals)).collect();
        (0..parts.len()).any(|i| {
            leaking[i]
                && !(0..parts.len()).any(|j| {
                    if j == i || leaking[j] {
                        return false;
                    }
                    let mark = self.snapshot();
                    let below = self.is_sub(parts[i], parts[j]);
                    self.rollback(&mark);
                    below
                })
        })
    }

    /// The parts of the type dotty's typer gives the result `a` (typed `e`, its own type `own`
    /// where its match or conditional recorded it in `branches`) of the block, the branches of a
    /// match or a conditional each (their join): a reference to a value of the block (a val, a
    /// var, an object) its singleton, `TermRef`, and a val selected from one through it; a
    /// literal its constant type; an ascription its written type; anything else the type it
    /// was typed with, which an application's result is (`O.n()` an `Int`, `List(new C)` a
    /// `List[C]`).
    #[allow(clippy::too_many_arguments)]
    fn result_parts(&mut self, ast: &ast::Ast, a: ExprId, e: TExprId, own: Option<TypeId>, locals: &BlockLocals, branches: &FxMap<TExprId, Vec<TypeId>>, out: &mut Vec<TypeId>) {
        let recorded = branches.get(&e).cloned().unwrap_or_default();
        match (ast.expr(a), self.prog.expr(e)) {
            (Expr::Typed(..), _) => out.extend(own),
            (Expr::Parens(x) | Expr::Unchecked(x), _) => self.result_parts(ast, x, e, own, locals, branches, out),
            (Expr::Block(stmts), TExpr::Block(_, r)) => match ast.stmt_list(stmts).last() {
                Some(&Stmt::Expr(last)) => self.result_parts(ast, last, r, own, locals, branches, out),
                _ => out.extend(own),
            },
            (Expr::If(_, t, Some(f)), TExpr::If(_, tt, Some(tf))) if recorded.len() == 2 => {
                self.result_parts(ast, t, tt, Some(recorded[0]), locals, branches, out);
                self.result_parts(ast, f, tf, Some(recorded[1]), locals, branches, out);
            }
            (Expr::Match(_, cases), TExpr::Match(_, tcases)) if ast.case_list(cases).len() == tcases.len as usize && recorded.len() == tcases.len as usize => {
                let bodies: Vec<(ExprId, TExprId)> =
                    ast.case_list(cases).iter().zip(&self.prog.cases[tcases.range()]).map(|(c, t)| (c.body, t.body)).collect();
                for ((c, t), ty) in bodies.into_iter().zip(recorded) {
                    self.result_parts(ast, c, t, Some(ty), locals, branches, out);
                }
            }
            _ => {
                let part = self.reference_type(e, locals).or_else(|| self.constant_part(e)).or(own);
                out.extend(part);
            }
        }
    }

    /// The constant type dotty gives a literal, or an operation it folds, which no other
    /// branch's singleton is below (`if c then k else 0` keeps `k`): none for an ascribed one.
    fn constant_part(&mut self, e: TExprId) -> Option<TypeId> {
        if self.widened_constant(e) {
            return None;
        }
        let v = self.fold_constant_as_typed(e)?;
        Some(self.types.lit(v))
    }

    /// The `TermRef` dotty types a reference `e` to a term of the block with (a val, a var, an
    /// object, a parameterless def), or a member of one selected through it (`O.v`, `O.m`);
    /// none for what is no such reference.
    fn reference_type(&mut self, e: TExprId, locals: &BlockLocals) -> Option<TypeId> {
        match self.prog.expr(e) {
            TExpr::Local(s) if self.term_reference(s) && self.block_term(s, locals) => Some(self.types.mk(Type::Term(s))),
            TExpr::CallStatic(s, args) if args.len == 0 && self.term_reference(s) && self.block_term(s, locals) => Some(self.types.mk(Type::Term(s))),
            TExpr::Field(r, f) | TExpr::CallMethod(r, f, ListRef { len: 0, .. }) if self.term_reference(f) => {
                let prefix = self.reference_type(r, locals)?;
                Some(self.types.mk(Type::Select(prefix, f)))
            }
            _ => None,
        }
    }

    /// A val, a var, an object or a parameterless def, whose reference dotty's tree types as a
    /// `TermRef`.
    fn term_reference(&mut self, s: SymId) -> bool {
        let (kind, by_name) = (self.syms.sym(s).kind, self.syms.sym(s).by_name);
        !by_name && match kind {
            SymKind::Val | SymKind::Var | SymKind::Object(_) => true,
            SymKind::Def => self.sig_arc(s).clauses.is_empty(),
            _ => false,
        }
    }

    /// dotty's `escapingRefs` (`Type.namedPartsWith`, `NamedPartsAccumulator`): whether a
    /// named part anywhere in `t` is one of the block's definitions, a value's singleton or a
    /// class: in a prefix, a type argument, a refinement, a bound, a match type, or the type
    /// of a term a singleton names (`List[k.type]` of a `val k`).
    fn escapes_block(&mut self, t: TypeId, locals: &BlockLocals) -> bool {
        // The types seen, `NamedPartsAccumulator`'s set: a finite type however deep, a cycle
        // through a term's type once.
        let mut seen: FxMap<TypeId, ()> = FxMap::default();
        let mut work = vec![t];
        while let Some(t) = work.pop() {
            let t = self.deref(t);
            if seen.insert(t, ()).is_some() {
                continue;
            }
            // A retained form's record's types and what it is made over (no annotation's arguments: the accumulator's
            // `applyToAnnot`).
            if self.semantic {
                if let Some((under, r)) = self.types.form_of(t) {
                    work.extend(self.types.retention_types(r, false));
                    work.push(under);
                    continue;
                }
            }
            match self.types.get(t) {
                Type::Term(s) => {
                    if self.block_term(s, locals) {
                        return true;
                    }
                    // The term's type where it is known: one whose result is being inferred has none.
                    let under = match self.syms.sym_cells.get(s.0) {
                        crate::symbols::Completion::Done => self.syms.sym(s).info.sig.as_ref().map(|g| g.ret),
                        _ => None,
                    };
                    work.extend(under);
                }
                Type::Select(p, _) | Type::Member(p, _) => work.push(p),
                Type::This(c) => {
                    if self.local_class(c, locals) {
                        return true;
                    }
                }
                Type::Class(c, args) => {
                    if self.local_class(c, locals) {
                        return true;
                    }
                    work.extend_from_slice(self.types.items(args));
                }
                Type::AppParam(_, args) | Type::AppVar(_, args) | Type::Alias(_, args) => work.extend_from_slice(self.types.items(args)),
                Type::AppMember(m, args) => {
                    work.extend_from_slice(self.types.items(args));
                    work.push(m);
                }
                Type::Union(a, b, _) | Type::Inter(a, b) | Type::BoundedWild(a, b) => work.extend([a, b]),
                Type::Refined(p, r) => {
                    work.push(p);
                    match self.types.refinement(r) {
                        Refinement::Alias(_, a) | Refinement::Val(_, _, a) => work.push(a),
                        Refinement::Bounds(_, lo, hi) => work.extend([lo, hi]),
                        Refinement::Term(_, _, l) => work.extend_from_slice(self.types.items(l)),
                    }
                }
                Type::Match(scrutinee, m) => {
                    let info = self.types.match_info(m);
                    work.extend([scrutinee, info.bound]);
                    work.extend(info.cases.iter().flat_map(|c| [c.pattern, c.body]));
                }
                // A recursive refinement through its parent, as dotty's accumulator folds a `RecType`.
                Type::Rec(body) => work.push(body),
                Type::Lambda(_, body) | Type::Poly(_, body) => work.push(body),
                _ => {}
            }
        }
        false
    }

    /// A val, var or def of the block: made in the lambda, outside the match, and no parameter
    /// of the lambda's own.
    fn block_term(&self, s: SymId, locals: &BlockLocals) -> bool {
        let sym = self.syms.sym(s);
        sym.file == self.env.file && within(sym.span, locals.outer) && !within(sym.span, locals.inner) && !locals.own.contains(&s)
    }

    fn local_class(&self, c: ClassId, locals: &BlockLocals) -> bool {
        let info = self.syms.class(c);
        info.file == self.env.file && within(info.span, locals.outer) && !within(info.span, locals.inner)
    }

    /// The match `m` that ends a block a partial function is made of: scalac's E211 at it, and
    /// the checks of the cases of the matches in it, which scalac's pattern matcher runs after,
    /// hidden by it (`UniqueMessagePositions`: a message hides a later one of no higher level
    /// whose place overlaps its own). The checks are those the body's typing deferred from
    /// `mark` on, quietened in place as `quiet_repeated_matches` does.
    fn match_not_partial(&mut self, m: ExprId, mark: usize) {
        let span = self.cur_ast().expr_span(m);
        self.warn_as(span, "match expression in result of block will not be used to synthesize partial function", crate::source::Warning::id(crate::warnings::id::MATCH_IS_NOT_PARTIAL_FUNCTION).by(crate::source::Group::RefChecks));
        let file = self.env.file;
        for d in &mut self.deferred_matches[mark..] {
            if d.file == file && d.span.start >= span.start && d.span.end <= span.end {
                d.quiet = true;
            }
        }
    }

    /// The callee a lambda's body applies to its parameters, and each parameter's place among
    /// the arguments (dotty's `calleeType`, Typer.typedFunctionValue): the body is an
    /// application, every parameter of the lambda stands exactly once among its arguments, as an
    /// identifier or as `x*` (`paramIndices`, `refersTo`), and the function part names none of
    /// them (`containsParamRef`). An argument written in parentheses or in braces is a node of
    /// its own there (`Parens`, `Block`) and no identifier; the parser keeps neither node but
    /// the span of what it collapsed (`Ast::written_arg`), which opens with the parenthesis or
    /// the brace. A colon argument's indented region is the expression itself (`blockExpr`'s
    /// `simplify`), whatever the parser recorded of it. A body that is a block there, a
    /// closure's of a block's statement or one in braces, is no application (`Ast::is_block_body`).
    fn callee_arguments(&self, body: ExprId, lps: &[ast::LambdaParam]) -> Option<(ExprId, Vec<usize>)> {
        let ast = self.cur_ast();
        if ast.is_block_body(body) {
            return None;
        }
        let Expr::Apply(f, args) = ast.expr(body) else { return None };
        let text = self.source(self.env.file).text.as_bytes();
        let bare = |a: ExprId| !ast.written_arg(a).is_some_and(|(written, _)| matches!(text.get(written.start as usize), Some(b'(' | b'{')));
        let refers_to = |a: ExprId, param: Name| {
            if !bare(a) {
                return false;
            }
            let a = match ast.expr(a) {
                Expr::Typed(inner, t) if matches!(ast.ty(t), TyExpr::Repeated(_)) => inner,
                _ => a,
            };
            bare(a) && matches!(ast.expr(a), Expr::Ident(n) if n == param)
        };
        let mut places = Vec::with_capacity(lps.len());
        for lp in lps {
            let mut found = ast.expr_list(args).iter().enumerate().filter(|&(_, &a)| refers_to(a, lp.name)).map(|(at, _)| at);
            let place = found.next()?;
            if found.next().is_some() {
                return None;
            }
            places.push(place);
        }
        // The function part names no parameter of the lambda (dotty's `containsParamRef`, a fold
        // over the whole part). teq reads a parameter type from a path and its type arguments
        // (`callee_formal`): the path's identifiers, and any term identifier in a type
        // argument's tree (`one[x.type](x)`), which is resolved before the parameter is bound.
        let params: Vec<Name> = lps.iter().map(|lp| lp.name).collect();
        let mut part = f;
        loop {
            match ast.expr(part) {
                Expr::TypeApply(g, targs) => {
                    if ast.ty_list(targs).iter().any(|&t| crate::parser::references_name(ast, t, &params)) {
                        return None;
                    }
                    part = g;
                }
                Expr::Select(g, _) => part = g,
                Expr::Ident(n) if params.contains(&n) => return None,
                _ => break,
            }
        }
        Some((f, places))
    }

    /// The parameter of the callee that parameter `i` of a lambda is the argument of, the type a
    /// parameter the expected type leaves open is typed from (`f(1, _)` takes the type of `f`'s
    /// second parameter): dotty's target of `inferredFromTarget`, the callee's `paramInfos` at
    /// the argument's place, a repeated parameter's as the sequence it is in the body
    /// (`translateFromRepeated`). `callee` holds `callee_arguments` of the body once asked.
    ///
    /// The callee is read from its declaration, where dotty types the function part against the
    /// arguments. Under an `open` formal, where the answer bounds a variable that would be `Any`,
    /// it is given only where the declaration is what that typing finds: not for a class another
    /// creator of which the arguments could select (`has_other_creators`), nor for a member seen
    /// through a class that is not its owner, whose parameter types are the owner's
    /// (`declared_in_place`).
    fn callee_formal(&mut self, callee: &mut Option<Option<(ExprId, Vec<usize>)>>, body: ExprId, lps: &[ast::LambdaParam], i: usize, open: bool) -> Option<CalleeFormal> {
        let (f, places) = callee.get_or_insert_with(|| self.callee_arguments(body, lps)).as_ref()?;
        let (f, position) = (*f, places[i]);
        let ast = self.cur_ast();
        // `identity[Int](_)`: the parameter's type is the instantiated method's.
        let (f, targs) = match ast.expr(f) {
            Expr::TypeApply(g, targs) => (g, Some(targs)),
            _ => (f, None),
        };
        let callee = self.static_ref(f)?;
        // The class the application constructs: a class's, a companion's, or an enum case's,
        // whose application is its constructor's with the result widened to the enum.
        let constructed = self.constructed_class(callee).or_else(|| self.enum_case_class(callee));
        if targs.is_some() && constructed.is_some() {
            return None;
        }
        if open && !self.declared_in_place(callee) {
            return None;
        }
        if let Some(c) = constructed {
            self.complete_class(c);
            if open && self.has_other_creators(c) {
                return None;
            }
            let (p, count) = {
                let info = self.syms.class(c);
                if !info.tparams.is_empty() {
                    return None;
                }
                let clause = info.ctor.iter().find(|c| !c.is_using)?;
                (clause.params.get(position)?.clone(), clause.params.len())
            };
            if p.repeated && self.spread_beside_argument(body, count) {
                return None;
            }
            let spread = p.repeated && self.spread_argument(body, position);
            return Some(CalleeFormal { spread, ..self.declared_formal(&p, p.ty) });
        }
        let sym = callee.sym()?;
        // Kept while the type arguments are resolved against its type parameters.
        let sig = self.sig_arc(sym);
        if self.syms.sym(sym).kind == SymKind::Def {
            let clause = sig.clauses.iter().find(|c| !c.is_using)?;
            let p = clause.params.get(position)?;
            if p.repeated && self.spread_beside_argument(body, clause.params.len()) {
                return None;
            }
            let spread = p.repeated && self.spread_argument(body, position);
            return match targs {
                None if sig.tparams.is_empty() => Some(CalleeFormal { spread, ..self.declared_formal(p, p.ty) }),
                Some(targs) if ast.ty_list(targs).len() == sig.tparams.len() => {
                    // The arguments are resolved again with the call, which reports what fails.
                    let mark = self.diags.items.len();
                    let targs = ast.ty_list(targs).to_vec();
                    let subst: Subst = sig.tparams.iter().copied().zip(targs.into_iter().map(|t| self.resolve_type(t))).collect();
                    if self.diags.items.len() > mark {
                        self.drop_reported_since(mark);
                        return Some(CalleeFormal { ty: ERROR, by_name: false, spread: false });
                    }
                    let ty = self.types.subst(p.ty, &subst);
                    Some(CalleeFormal { spread, ..self.declared_formal(p, ty) })
                }
                _ => None,
            };
        }
        if targs.is_some() {
            return None;
        }
        let (ptys, _) = self.as_function(sig.ret)?;
        let ty = *ptys.get(position)?;
        Some(CalleeFormal { ty, by_name: self.by_name_arg(ty).is_some(), spread: false })
    }

    /// Whether the argument at `position` of the body's application is a sequence argument
    /// (`xs*`).
    fn spread_argument(&self, body: ExprId, position: usize) -> bool {
        let ast = self.cur_ast();
        let Expr::Apply(_, args) = ast.expr(body) else { return false };
        ast.expr_list(args).get(position).is_some_and(|&a| matches!(ast.expr(a), Expr::Typed(_, t) if matches!(ast.ty(t), TyExpr::Repeated(_))))
    }

    /// Whether the body's application gives the callee's repeated parameter, the last of `count`,
    /// a sequence argument (`xs*`) beside another argument. scalac refuses the application (the
    /// sequence argument "is not the only argument to be passed to the corresponding repeated
    /// parameter"); the typing of a repeated parameter's arguments here takes the first for the
    /// sequence, so a parameter typed from the callee as the sequence would be accepted there:
    /// no target is read, and the lambda is refused as it is without one.
    fn spread_beside_argument(&self, body: ExprId, count: usize) -> bool {
        let ast = self.cur_ast();
        let Expr::Apply(_, args) = ast.expr(body) else { return false };
        let args = ast.expr_list(args);
        args.len() > count && args[count - 1..].iter().any(|&a| matches!(ast.expr(a), Expr::Typed(_, t) if matches!(ast.ty(t), TyExpr::Repeated(_))))
    }

    /// The class of an enum case with parameters that `callee` names by the case's object: what
    /// its application constructs (`Callee::Proxy`), a class `constructed_class` leaves out, which
    /// answers for a companion of a class of kind `Class`. dotty's callee there is the companion's
    /// synthetic `apply` over the case's parameters (`Desugar.classDef`).
    fn enum_case_class(&self, callee: super::resolve::TermRef) -> Option<ClassId> {
        let c = self.syms.class(self.constructing_object(callee)?).companion?;
        (self.syms.class(c).kind == ClassKind::EnumCase).then_some(c)
    }

    /// Whether the callee `callee` names is declared where the reference finds it: a definition
    /// of a block or a package, a class, or a member of the very object or enclosing class it is
    /// read on. A member inherited there, or read on a value, has the parameter types of its
    /// owner, which the call sees from the prefix.
    fn declared_in_place(&self, callee: super::resolve::TermRef) -> bool {
        use super::resolve::TermRef;
        match callee {
            TermRef::Local(_) | TermRef::Global(_) | TermRef::Class(_) => true,
            TermRef::ModuleMember(c, s) | TermRef::This(c, s) => self.syms.sym(s).owner == Owner::Class(c),
            _ => false,
        }
    }

    /// Whether an application of the class `c` by its name can be another creator than its primary
    /// constructor: a secondary constructor, or an `apply` its companion has or inherits.
    fn has_other_creators(&mut self, c: ClassId) -> bool {
        // A case class's name applied is its synthesized `apply`, the primary alone
        // (`synthesized_apply`, `construct`): its secondary constructors are no creators a name selects.
        if !self.syms.class(c).ctors.is_empty() && !self.synthesized_apply(c) {
            return true;
        }
        let Some(o) = self.syms.class(c).companion else { return false };
        self.complete_class(o);
        let bases: Vec<ClassId> = self.syms.class(o).base_types.iter().map(|&(b, _)| b).collect();
        bases.into_iter().any(|b| self.syms.class(b).members.contains_key(&names::APPLY))
    }

    /// The declared parameter `p` of a method or a constructor, its type `ty` as the call sees
    /// it, as a lambda's parameter is typed from it.
    fn declared_formal(&mut self, p: &ParamSig, ty: TypeId) -> CalleeFormal {
        let mut ty = ty;
        if p.repeated {
            if let Some(seq) = self.seq_class() {
                ty = self.applied_class(seq, &[ty]);
            }
        }
        CalleeFormal { ty, by_name: p.by_name, spread: false }
    }

    /// Whether the formal `t` is an open variable that nothing bounds below: one dotty's
    /// `isFullyDefined` fails on under `IfBottom.fail` and maximizes under `flipBottom`.
    fn unbounded_below(&mut self, t: TypeId) -> bool {
        let head = self.deref(t);
        match self.types.get(head) {
            Type::Var(v) => self.tvars[v].inst.is_none() && self.tvars[v].lower.is_empty(),
            _ => false,
        }
    }

    /// Whether `ty` conforms to every bound above of the open variable `t`, as it does where `t`
    /// has none.
    fn within_upper_bounds(&mut self, t: TypeId, ty: TypeId) -> bool {
        let head = self.deref(t);
        let Type::Var(v) = self.types.get(head) else { return false };
        let upper = self.tvars[v].upper.clone();
        upper.into_iter().all(|u| self.frozen_sub(ty, u))
    }

    /// The type of a lambda parameter as the expected function type gives it. An open variable
    /// is solved from its bounds first, and one without any becomes `Any`, as scalac
    /// instantiates it before the body is typed (`sink(_.toString)` takes an `Any`).
    fn lambda_param_type(&mut self, t: TypeId) -> TypeId {
        let head = self.deref(t);
        if let Type::Var(v) = self.types.get(head) {
            if let Some(improved) = self.improved_lower_bound(v) {
                self.instantiate(v, improved);
                return improved;
            }
            if let Some(lower) = self.open_lower_bound(v) {
                self.instantiate(v, lower);
                self.maximize_bottom_vars(lower);
                return self.solve_in(lower);
            }
        }
        let solved = self.solve_if_var(t);
        let head = self.deref(t);
        let still_open = matches!(self.types.get(head), Type::Var(_));
        if self.canon(solved) == NOTHING && still_open {
            self.solve_maximized_in(t)
        } else {
            solved
        }
    }

    /// scalac's improvement of a variable bounded below by an empty collection only (`Nil`,
    /// `List.empty`): the collection class with a fresh variable for every covariant `Nothing`
    /// argument, so that the lambda body settles the element type
    /// (`foldLeft(Nil)((acc, x) => x :: acc)` is a `List[Int]`).
    fn improved_lower_bound(&mut self, v: TVarId) -> Option<TypeId> {
        let info = &self.tvars[v];
        if info.inst.is_some() || info.lower.len() != 1 {
            return None;
        }
        // scalac improves whatever the variable's other bounds (`IsFullyDefinedAccumulator
        // .instantiate`, Inferencing.scala:214-229) and keeps the improvement only where it
        // conforms to the full upper bound: `println(xs.foldLeft(Nil)(..))` bounds `B` by `Any`.
        let uppers: Vec<TypeId> = info.upper.clone();
        let mut lower = self.deref(info.lower[0]);
        if let Type::Class(c, EMPTY_LIST) = self.types.get(lower) {
            if self.syms.class(c).kind == ClassKind::Object {
                self.complete_class(c);
                lower = *self.syms.class(c).parents.first()?;
            }
        }
        let Type::Class(c, args) = self.types.get(lower) else { return None };
        // dotty improves an instance with no variable left open (`isFullyDefined(inst,
        // ForceDegree.none)` before `improve`): `Map[K, Nothing]` of `Map()` keeps its `K` open.
        let zonked = self.zonk(lower);
        if self.types.has_vars(zonked) {
            return None;
        }
        let n = self.types.items(args).len();
        self.settle_class(c);
        // A covariant `Nothing` argument of a first-order parameter (dotty's `improve` leaves a
        // higher-kinded parameter's argument alone: "we'd get the wrong kind", Inferencing.scala:207-209).
        let empty_covariant = |t: &mut Self, i: usize| {
            let a = t.types.items(args)[i];
            let covariant = t.syms.class(c).tparams.get(i).map_or(false, |&p| {
                let info = t.syms.tparam(p);
                info.variance == 1 && info.arity == 0
            });
            covariant && t.deref_canonical(a) == NOTHING
        };
        if !(0..n).any(|i| empty_covariant(self, i)) {
            return None;
        }
        let mut fresh = Vec::with_capacity(n);
        for i in 0..n {
            let a = self.types.items(args)[i];
            fresh.push(if empty_covariant(self, i) { self.fresh_var() } else { a });
        }
        let improved = self.types.class(c, &fresh);
        let mark = self.snapshot();
        for u in uppers {
            if !self.is_sub(improved, u) {
                self.rollback(&mark);
                return None;
            }
        }
        Some(improved)
    }

    /// The lower bound of the parameter's variable where it holds variables still open
    /// (`List[A]` of `foldLeft(List.empty)`, `A` the `empty`'s): dotty's
    /// `isFullyDefined(formal, failBottom)` instantiates the variable to it, leaving them open,
    /// and fails on one that nothing bounds below, which `inferredFromTarget`'s `flipBottom`
    /// then maximizes (`acc: List[Any]`, Typer.typedFunctionValue).
    fn open_lower_bound(&mut self, v: TVarId) -> Option<TypeId> {
        let info = &self.tvars[v];
        if info.inst.is_some() || info.lower.len() != 1 {
            return None;
        }
        let uppers: Vec<TypeId> = info.upper.clone();
        let lower = self.zonk(info.lower[0]);
        if !self.types.has_vars(lower) {
            return None;
        }
        let mark = self.snapshot();
        for u in uppers {
            if !self.is_sub(lower, u) {
                self.rollback(&mark);
                return None;
            }
        }
        Some(lower)
    }

    /// Instantiates the open variables of `t` that nothing bounds below to their upper bound,
    /// as dotty's `ForceDegree.flipBottom` maximizes them (`IfBottom.flip`).
    pub(super) fn maximize_bottom_vars(&mut self, t: TypeId) {
        let mut vars = Vec::new();
        self.collect_vars(t, &mut vars);
        self.maximize_bottom(vars);
    }

    /// `maximize_bottom_vars` over the variables made from `first` on: an inline call's type
    /// arguments, which dotty's `Inliner` defines fully under `ForceDegree.flipBottom`.
    pub(super) fn maximize_bottom_from(&mut self, first: usize) {
        let vars: Vec<TVarId> = (first..self.tvars.len()).map(|i| self.tvars.id(i)).collect();
        self.maximize_bottom(vars);
    }

    pub(super) fn maximize_bottom(&mut self, vars: Vec<TVarId>) {
        for w in vars {
            let info = &self.tvars[w];
            if info.inst.is_some() || !info.lower.is_empty() {
                continue;
            }
            let uppers = info.upper.clone();
            // A bound that is the variable itself, an ordering with one instantiated to it since (the lambda's
            // `El2 >: El1` once `El2` is `El1`), bounds nothing: dotty's `replace` drops it.
            let own = self.types.mk(Type::Var(w));
            let uppers: Vec<TypeId> = uppers.into_iter().filter(|&u| self.deref(u) != own).collect();
            let top = uppers.into_iter().reduce(|a, b| self.types.inter(a, b)).unwrap_or(ANY);
            self.instantiate(w, top);
        }
    }

    /// Solves a still-open inference variable from the bounds collected so far.
    pub fn solve_if_var(&mut self, t: TypeId) -> TypeId {
        let t = self.deref(t);
        match self.types.get(t) {
            Type::Var(v) => {
                let info = &self.tvars[v];
                if info.lower.is_empty() && info.upper.is_empty() {
                    return NOTHING;
                }
                self.solve_var(v);
                self.zonk(t)
            }
            _ => self.zonk(t),
        }
    }

    /// A block, `span` its source where it is an expression of its own (a constructor's
    /// statements after the self call are none).
    pub(super) fn type_block(&mut self, stmts: ListRef, expected: Option<TypeId>, span: Option<Span>) -> (TExprId, TypeId) {
        let ast = self.cur_ast();
        let file = self.env.file;
        let items: Vec<Stmt> = ast.stmt_list(stmts).to_vec();
        // A class of a stored body's block is the body's own, copied at each expansion
        // (`InlineDefinition::classes`); an object, a trait, an enum or a case class of one holds
        // the body back.
        let stores = self.stores_classes();
        if self.checks_inline_definition() && self.refuses_case_classes(&items) {
            return (self.prog.add(TExpr::Unit), expected.unwrap_or(ERROR));
        }
        let held = |d: &crate::ast::DefId| match &ast.def(*d).kind {
            DefKind::Class(_) => !stores,
            _ => false,
        };
        if self.checks_inline_definition() && items.iter().any(|s| matches!(s, Stmt::Def(d) if held(d))) {
            self.note_held(crate::tir::HeldForm::LocalClass);
            return (self.prog.add(TExpr::Unit), expected.unwrap_or(ERROR));
        }
        let imports_scope = self.env.imports.len();
        let body_imports = self.inline.body_imports.len();
        let import_aliases = self.inline.import_aliases.len();
        let deferred = self.deferred_classes.len();
        let pending_imports = if self.inline.checking > 0 { self.pending_imports_mark() } else { None };
        let pending_trees = self.block_trees_mark();
        self.push_scope();
        self.local_blocks.push(super::resolve::LocalBlock { file, stmts, frame_depth: self.env.frames.len(), imports_scope, next: 0, standing: None, alias_sites: Vec::new() });
        // What stands here is the place of the methods and the givens the block defines (`Worker::standing_of`).
        // One reading of the statements for both: whether the block defines a method or a given, and whether it
        // defines an inline method.
        let (mut defines, mut cursor) = (false, false);
        for s in items.iter() {
            if let Stmt::Def(d) = s {
                let def = ast.def(*d);
                match def.kind {
                    DefKind::Fun(_) => {
                        defines = true;
                        cursor |= def.mods & mods::INLINE != 0;
                    }
                    DefKind::Given(_) => defines = true,
                    _ => {}
                }
            }
        }
        if defines {
            let standing = Box::new(self.standing_here());
            if let Some(b) = self.local_blocks.last_mut() {
                b.standing = Some(standing);
            }
        }
        if cursor {
            let frame = self.env.frames.len() - 1;
            let made = self.made_here(true);
            self.inline.blocks.push(super::inline::BlockCursor { frame, file, stmts, at: 0, imports_scope, made });
        }
        let mut defined: Vec<(Name, &'static str)> = Vec::new();
        // The named classes the block defines, which the IR lifts out of it: the pickle writes
        // them among its statements (`Capture::block_classes`).
        let mut classes: Vec<ClassId> = Vec::new();
        // The objects this pass has entered: one entered ahead of its statement (an enum's companion) is not
        // entered again there, and one an earlier typing of the block entered (`def_classes` keeps its class
        // through a retraction) is entered and bound again, as a local class is.
        let mut entered: Vec<ast::DefId> = Vec::new();
        for s in &items {
            let Stmt::Def(d) = s else { continue };
            let def = ast.def(*d);
            let is_object = matches!(&def.kind, DefKind::Class(cls) if cls.kind == ast::ClassKind::Object);
            if is_object || matches!(def.kind, DefKind::Fun(_) | DefKind::Val { pat: None, .. }) {
                // Local methods cannot be overloaded, as in Scala; an object is a term too.
                if let Some(&(_, kind)) = defined.iter().find(|(n, _)| *n == def.name) {
                    let msg = format!("{0} is already defined as {1} {0}", self.name_str(def.name), kind);
                    self.error(def.span, msg);
                }
                let kind = match def.kind {
                    DefKind::Fun(_) => "method",
                    DefKind::Class(_) => "object",
                    _ if def.mods & mods::MUTABLE != 0 => "variable",
                    _ => "value",
                };
                defined.push((def.name, kind));
            }
            match &def.kind {
                DefKind::Fun(f) => {
                    if def.mods & mods::INLINE != 0 && self.checks_inline_definition() {
                        self.error(def.span, "Implementation restriction: nested inline methods are not supported");
                    }
                    let sym = self.syms.new_sym(def.name, SymKind::Def, def.mods, Owner::Local, file, Some(*d), def.span);
                    let mut info = self.syms.sym_mut(sym);
                    info.is_extension = f.is_extension;
                    info.ext_tparams = f.ext_tparams;
                    info.ext_clauses = f.ext_clauses;
                    if self.index.is_some() {
                        self.index_local(sym);
                    }
                    self.def_syms.insert(file.0 as usize, *d, sym);
                    self.bind_local(def.name, sym);
                    if def.mods & mods::IMPLICIT != 0 {
                        self.bind_given(sym);
                    }
                }
                // A local class is entered like a top-level one and lifted with what it
                // captures, as an anonymous class is; its members see the block from here on.
                DefKind::Class(cls) => match cls.kind {
                    ast::ClassKind::Class | ast::ClassKind::Trait => {
                        if def.mods & mods::CASE != 0 {
                            self.check_case_class_in_inline(def.span);
                        }
                        self.enter_def(file, Owner::Local, *d);
                        let c = *self.def_classes.get(file.0 as usize, &d).expect("the local class was entered");
                        classes.push(c);
                        if stores {
                            self.note_stored_class(c);
                        } else {
                            self.name_retyped_product_class(c);
                        }
                        self.set_anon_env(c, Arc::new(self.env.clone()));
                        self.bind_local_class(def.name, c);
                        self.link_local_companion(c, def.name);
                    }
                    // The companion of an enum entered before it already.
                    ast::ClassKind::Object if entered.contains(d) => {}
                    ast::ClassKind::Object => {
                        self.enter_local_object(file, *d);
                        entered.push(*d);
                        if let Some(&c) = self.def_classes.get(file.0 as usize, d) {
                            classes.push(c);
                            if stores {
                                self.note_stored_class(c);
                            }
                        }
                    }
                    ast::ClassKind::Enum => {
                        // An object of the enum's name written after it is its companion, which
                        // takes the enum's members: entered first.
                        let later = items.iter().find_map(|t| match t {
                            Stmt::Def(o) if !entered.contains(o)
                                && matches!(&ast.def(*o).kind, DefKind::Class(k) if k.kind == ast::ClassKind::Object)
                                && ast.def(*o).name == def.name =>
                            {
                                Some(*o)
                            }
                            _ => None,
                        });
                        if let Some(o) = later {
                            self.enter_local_object(file, o);
                            entered.push(o);
                            if let Some(&c) = self.def_classes.get(file.0 as usize, &o) {
                                if stores {
                                    self.note_stored_class(c);
                                }
                            }
                        }
                        self.enter_local_enum(file, *d);
                        if let Some(&c) = self.def_classes.get(file.0 as usize, d) {
                            let companion = self.syms.class(c).companion;
                            // A product's inline body's enum is named at each expansion, its
                            // companion made for it with it.
                            if !stores {
                                self.name_retyped_product_class(c);
                                if let Some(m) = companion.filter(|&m| self.syms.class(m).def.is_none()) {
                                    let name = self.syms.class(c).name;
                                    self.syms.class_mut(m).name = name;
                                }
                                // Made with the enum where an expansion makes it, its cases too.
                                if self.syms.class(c).made_at.is_some() {
                                    let span = self.syms.class(c).span;
                                    let children = self.syms.class(c).children.clone();
                                    for k in companion.into_iter().chain(children) {
                                        self.note_made_at(k, span, false);
                                    }
                                }
                            }
                            classes.extend(std::iter::once(c).chain(companion.filter(|&k| self.syms.class(k).owner == Owner::Local)));
                            if stores {
                                self.note_stored_class(c);
                                if let Some(companion) = companion {
                                    self.note_stored_class(companion);
                                }
                            }
                        }
                    }
                    ast::ClassKind::EnumCase => {}
                },
                DefKind::TypeAlias { rhs, .. } if !rhs.map_or(false, |r| self.names_term_path(r)) => self.declare_local_alias(file, *d),
                // A given alias with type or term parameters is a method (dotty's `Parsers.givenDef`, `hasParams`: a
                // `DefDef`), a local one entered as a local `implicit def` is, its signature its definition's.
                DefKind::Given(g) if g.alias.is_some() && (!g.tparams.is_empty() || !g.clauses.is_empty()) => {
                    if def.mods & mods::INLINE != 0 && self.checks_inline_definition() {
                        self.error(def.span, "Implementation restriction: nested inline methods are not supported");
                    }
                    // dotty's `checkNoDoubleDeclaration`, at the definition's point: its name, an anonymous one's
                    // clause after `given`.
                    if let Some(&(_, kind)) = defined.iter().find(|(n, _)| *n == def.name) {
                        let msg = format!("{0} is already defined as {1} {0}", self.name_str(def.name), kind);
                        let at = self.given_point(file, def.span);
                        self.error(at, msg);
                    }
                    defined.push((def.name, "given instance"));
                    let sym = self.syms.new_sym(def.name, SymKind::Def, def.mods | mods::GIVEN, Owner::Local, file, Some(*d), def.span);
                    if self.index.is_some() {
                        self.index_local(sym);
                    }
                    self.def_syms.insert(file.0 as usize, *d, sym);
                    self.bind_local(def.name, sym);
                    self.bind_given(sym);
                }
                DefKind::Given(g) if g.alias.is_none() && (!g.tparams.is_empty() || !g.clauses.is_empty()) => {
                    self.enter_local_given_class(file, *d);
                    if let Some(&c) = self.def_classes.get(file.0 as usize, d) {
                        classes.push(c);
                        if stores {
                            self.note_stored_class(c);
                        }
                    }
                }
                DefKind::Given(g) if g.alias.is_none() && g.tparams.is_empty() && g.clauses.is_empty() => {
                    self.enter_local_given_object(file, *d);
                    if let Some(&c) = self.def_classes.get(file.0 as usize, d) {
                        classes.push(c);
                        if stores {
                            self.note_stored_class(c);
                        }
                    }
                }
                // A lazy val with a declared type may be named before its definition, by the
                // lazy vals and methods above it.
                DefKind::Val { pat: None, ty: Some(t), rhs: Some(_) } if def.mods & mods::LAZY != 0 => {
                    let declared = self.resolve_type(*t);
                    let sym = self.new_local(def.name, SymKind::Val, declared, def.span);
                    self.syms.sym_mut(sym).mods |= def.mods & (mods::LAZY | mods::IMPLICIT);
                    self.def_syms.insert(file.0 as usize, *d, sym);
                    self.bind_local(def.name, sym);
                    if def.mods & mods::IMPLICIT != 0 {
                        self.bind_given(sym);
                    }
                }
                _ => {}
            }
        }
        let mut out: Vec<TStmt> = Vec::with_capacity(items.len());
        let mut result: Option<(TExprId, TypeId)> = None;
        let n = items.len();
        for (i, s) in items.iter().enumerate() {
            if cursor {
                if let Some(b) = self.inline.blocks.last_mut() {
                    b.at = i;
                }
            }
            if let Some(b) = self.local_blocks.last_mut() {
                b.next = i;
            }
            match *s {
                Stmt::Expr(e) if i + 1 == n => result = Some(self.type_expr_adapted(e, expected)),
                Stmt::Expr(e) => {
                    let mark = self.failure_mark();
                    let (te, ty) = self.type_expr(e, None);
                    self.warn_pure_statement(e, te, ty, mark);
                    self.mark_removed_statement(e, te);
                    out.push(TStmt::Expr(te));
                }
                Stmt::Def(d) => {
                    self.type_local_def(d, &mut out);
                    if let (Some(s), true) = (span, self.capturing()) {
                        if let Some(&sym) = self.def_syms.get(file.0 as usize, &d).filter(|&&sym| self.is_inline_callee(sym)) {
                            let from = self.ast(file).def(d).span.start;
                            self.capture_block_stmts(s, out.len() as u32, from, vec![crate::tir::capture::BlockStmt::InlineDef(sym)]);
                        }
                        // A type alias stands among the statements, as scalac's pickle keeps it.
                        if let Some(a) = self.block_alias_of(d) {
                            let from = self.ast(file).def(d).span.start;
                            self.capture_block_stmts(s, out.len() as u32, from, vec![crate::tir::capture::BlockStmt::TypeAlias(a)]);
                        }
                    }
                }
                Stmt::Import(i) => {
                    let entered = self.enter_imports(ast.import_stmt(i), imports_scope);
                    if let (Some(s), true) = (span, self.capturing()) {
                        let from = ast.import_stmt(i).first().map_or(0, |c| c.span.start);
                        self.capture_block_imports(s, out.len() as u32, from, &entered);
                    }
                    if pending_imports.is_some() {
                        self.note_imports(out.len() as u32, entered);
                    }
                }
            }
        }
        if cursor {
            self.inline.blocks.pop();
        }
        if self.deferred_classes.len() > deferred {
            self.finish_deferred_classes(deferred, true);
        }
        self.pop_scope();
        self.local_blocks.pop();
        self.env.imports.truncate(imports_scope);
        self.inline.body_imports.truncate(body_imports);
        for alias in self.inline.import_aliases.drain(import_aliases..) {
            self.inline.args.remove(&alias);
        }
        let (res, ty) = match result {
            Some(r) => r,
            None => (self.prog.add(TExpr::Unit), self.b.t_unit),
        };
        let l = self.prog.stmts.push_slice(&out);
        let block = self.prog.add(TExpr::Block(l, res));
        // A call in the block of a local trait's lifted member typed before the trait was
        // lifted, in a local def or a closure, passes its proxies (`LambdaLift.addFreeArgs`).
        self.adapt_block_calls(block);
        if self.made_watch {
            self.made_local.extend(classes.iter().map(|&c| super::Made { file, anon: None, class: c, drop: 0 }));
        }
        if !classes.is_empty() {
            // What a JVM build of products writes of the block (`Program::block_classes`).
            if self.open_world {
                self.note_block_classes(block, classes.clone());
            }
            if self.capturing() {
                self.capture_block_classes(block, classes);
            }
        }
        self.note_block_imports(block, pending_imports);
        self.note_block_trees(block, pending_trees);
        (block, ty)
    }

    /// Types against an expected type when one is usable, adapting the result to it.
    pub fn type_expr_adapted(&mut self, e: ExprId, expected: Option<TypeId>) -> (TExprId, TypeId) {
        let Some(exp) = self.concrete_expected(expected) else { return self.type_expr(e, expected) };
        let (te, ty) = self.type_expr(e, Some(exp));
        let discards = self.canon(exp) == self.b.t_unit;
        if discards {
            self.warn_discarded(e, te, ty);
        }
        let span = self.cur_ast().expr_span(e);
        // The expression keeps its own type where it conforms as it stands, as scalac's tree
        // does (`{ ..; new C }` is a `C`, a throwing branch a `Nothing`, a context function
        // applied its result); an adaptation gives it the expected one.
        let (adapted, ty) = self.adapt_typed(te, ty, exp, span);
        if discards {
            self.mark_removed_discard(e, te, adapted);
        }
        (adapted, if ty == ERROR { exp } else { ty })
    }

    /// The expected type of the branches of an `if` or `match`. An application of an unsolved
    /// type constructor variable (`G[B]` of a `traverse`) is left for the join of the branches to
    /// be unified with, so that `Some(x)` and `None` make `G` an `Option`.
    /// The type of an `if` or `match` checked against an expected type: the join of what its
    /// branches were typed as, which is what scalac gives the tree (`typedMatch`'s and `typedIf`'s
    /// `lub` of the branches, a branch's constant among them), where that is known and conforms;
    /// the expected type otherwise.
    pub fn joined_branches(&mut self, expected: TypeId, branches: &[TypeId]) -> TypeId {
        let mut acc = NOTHING;
        for &t in branches {
            // A branch that throws joins to the other branch.
            if self.canon(t) == NOTHING {
                continue;
            }
            if t == ERROR || self.types.has_vars(t) {
                return expected;
            }
            acc = if acc == NOTHING { t } else { self.lub(acc, t) };
        }
        if acc != NOTHING && acc != expected && self.is_sub(acc, expected) {
            acc
        } else {
            expected
        }
    }

    pub fn branch_expected(&mut self, expected: Option<TypeId>) -> Option<TypeId> {
        let t = self.concrete_expected(expected)?;
        match self.types.get(t) {
            // A constructor variable its bounds pin (`F` of `Kleisli { case .. }` against a
            // `Kleisli[[x] =>> OptionT[G, x], A, B]`) is that type for the branches.
            Type::AppVar(v, _) if self.pin_var(v) => Some(self.deref(t)),
            Type::AppVar(..) => None,
            _ => Some(t),
        }
    }

    /// Instantiates `v` to the one type without variables that all its bounds name.
    fn pin_var(&mut self, v: TVarId) -> bool {
        let info = &self.tvars[v];
        if info.inst.is_some() || info.lower.is_empty() || info.upper.is_empty() {
            return false;
        }
        let bounds: Vec<TypeId> = info.lower.iter().chain(info.upper.iter()).copied().collect();
        let first = self.zonk(bounds[0]);
        let canonical = self.canon(first);
        if first == ERROR || self.types.has_vars(first) || !bounds[1..].iter().all(|&b| {
            let z = self.zonk(b);
            self.same_type(z, canonical)
        }) {
            return false;
        }
        self.instantiate(v, first);
        true
    }

    /// The expected type of the branches of an `if` or `match` without a usable one: an open
    /// variable that collects the types of the branches typed so far as lower bounds, next to
    /// the bounds of an open expected type. It is a hint for the type arguments a branch leaves
    /// open (`Map.empty` next to a `Map[Int, String]`); nothing is checked against it.
    pub fn branch_guide(&mut self, expected: Option<TypeId>) -> TypeId {
        let outer = match expected.map(|t| self.deref(t)).map(|t| self.types.get(t)) {
            Some(Type::Var(v)) => Some(v),
            _ => None,
        };
        if let Some(v) = outer.filter(|&v| self.tvars[v].guide) {
            return self.types.mk(Type::Var(v));
        }
        let g = self.fresh_var();
        let Type::Var(gv) = self.types.get(g) else { unreachable!() };
        if let Some(v) = outer {
            let (lower, upper) = (self.tvars[v].lower.clone(), self.tvars[v].upper.clone());
            self.tvars[gv].lower = lower;
            self.tvars[gv].upper = upper;
            // The bounds the variable's parameter declares are the guide's too: a bound taken over is no
            // narrowing of them (`instDirection` of a branch typed against the variable itself).
            let (declared_lower, declared_upper) = self.tvars[v].declared();
            self.tvars[gv].set_declared(declared_lower, declared_upper);
        }
        self.tvars[gv].guide = true;
        g
    }

    /// A branch's type becomes a lower bound of the branches' guide where it conforms to it: a branch not
    /// recovered (`widen_lambda_result`) leaves the guide as it was, as the reference's failed comparison of
    /// the branch with `?B` leaves the constraint as it was.
    pub fn guide_with(&mut self, guide: TypeId, branch_ty: TypeId) {
        let Type::Var(g) = self.types.get(guide) else { return };
        let branch_ty = self.zonk(branch_ty);
        if branch_ty == ERROR || self.tvars[g].lower.contains(&branch_ty) {
            return;
        }
        let mark = self.snapshot();
        let fits = self.is_sub(branch_ty, guide);
        self.rollback(&mark);
        if fits {
            self.tvars[g].lower.push(branch_ty);
        }
    }

    /// Whether a type names a member or the singleton of a value (`et.Underlying`, `x.type`).
    fn names_term_path(&self, t: ast::TyExprId) -> bool {
        let ast = self.cur_ast();
        match ast.ty(t) {
            TyExpr::Select(..) | TyExpr::Singleton(_) => true,
            TyExpr::Apply(f, args) => self.names_term_path(f) || ast.ty_list(args).iter().any(|&a| self.names_term_path(a)),
            TyExpr::Union(a, b) | TyExpr::Inter(a, b) => self.names_term_path(a) || self.names_term_path(b),
            TyExpr::Tuple(items) => ast.ty_list(items).iter().any(|&a| self.names_term_path(a)),
            TyExpr::Fun(items, r) => ast.ty_list(items).iter().any(|&a| self.names_term_path(a)) || self.names_term_path(r),
            TyExpr::Annotated(inner, _) => self.names_term_path(inner),
            _ => false,
        }
    }

    /// A value definition of a block entered where its right side is about to be typed: its symbol with the
    /// declared type (under completion where none is written), the capture's records of it, its name in scope
    /// from its own initialiser on, and the owner of what the initialiser makes. The caller cuts the owners back
    /// and ends `initialising` after the right side.
    fn enter_local_val(&mut self, name: Name, def_mods: ast::Mods, span: Span, holder: bool, declared: Option<TypeId>, ty: Option<TyExprId>) -> SymId {
        let ast = self.cur_ast();
        let kind = if def_mods & mods::MUTABLE != 0 { SymKind::Var } else { SymKind::Val };
        // Its reference is the `TermRef`, which carries no annotation of its type.
        let sym = self.new_local(name, kind, self.types.unannotated(declared.unwrap_or(ERROR)), span);
        let mut s = self.syms.sym_mut(sym);
        s.mods |= def_mods & (mods::LAZY | mods::IMPLICIT | mods::LIFTED);
        s.synthetic = holder;
        if declared.is_none() {
            s.state().set(Completion::InProgress);
        }
        let lost = def_mods & !(mods::LAZY | mods::IMPLICIT | mods::MUTABLE | mods::LIFTED);
        if self.capturing() && lost != 0 {
            self.capture_local(sym, |l| l.mods = lost);
        }
        // A type its pickle inferred is none the source wrote.
        if let (Some(t), true) = (ty, self.capturing()) {
            if !(self.in_converted_body() && ast.inferred_types.binary_search(&t.0).is_ok()) {
                self.capture_local(sym, |l| l.tpt = Some(t));
            }
        }
        self.bind_local(name, sym);
        if def_mods & mods::IMPLICIT != 0 {
            self.bind_given(sym);
        }
        // A pattern definition's holder is a synthetic owner, which a macro skips.
        if holder {
            self.sites.owners.push(SiteOwner::PatternTemp(span));
        } else {
            self.sites.owners.push(SiteOwner::Sym(sym));
            // Until the owners are cut back: nothing leaves the statement between.
            self.syms.sym_mut(sym).initialising = true;
        }
        sym
    }

    /// The value definition `val name: T = rhs` of a block, `T` written at `ty` and resolved to `declared`: a
    /// block's own, and a `for`'s alias that is a typed variable (`Desugar.makePatDef`'s `IdPattern`: the same
    /// `ValDef`). The name is in scope in its own initialiser, the right side is checked against the type.
    fn type_declared_local_val(&mut self, name: Name, def_mods: ast::Mods, span: Span, holder: bool, ty: TyExprId, declared: TypeId, rhs: ExprId) -> (SymId, TExprId) {
        let owners_depth = self.sites.owners.len();
        let sym = self.enter_local_val(name, def_mods, span, holder, Some(declared), Some(ty));
        // What its written type names is a type tree of the block (`written_paths`).
        if self.notes_type_trees() {
            for p in self.written_paths(ty, true) {
                self.note_pending_tree(p);
            }
        }
        // Its type's annotations, for the pickle (`ANNOTATEDtpt`).
        if self.capturing() && !self.cur_ast().type_annots.is_empty() {
            self.capture_type_annotations(ty);
        }
        let outer_inline_val = std::mem::replace(&mut self.inline_val_rhs, false);
        let init = self.check_expr(rhs, declared);
        self.inline_val_rhs = outer_inline_val;
        self.sites.owners.truncate(owners_depth);
        self.syms.sym_mut(sym).initialising = false;
        (sym, init)
    }

    fn type_local_def(&mut self, d: ast::DefId, out: &mut Vec<TStmt>) {
        let ast = self.cur_ast();
        let file = self.env.file;
        let def = ast.def(d);
        // scalac's E200: `final` says nothing of a local val, var or def (a local class may be final).
        if def.mods & ast::mods::FINAL != 0 && matches!(def.kind, DefKind::Val { .. } | DefKind::Fun(_)) {
            self.error_by(crate::source::Group::Parser, def.span, "The final modifier is not allowed on local definitions");
        }
        if !def.annots.is_empty() {
            self.enter_interop_annots(file, Owner::Local, def, None);
        }
        self.check_def_warnings(file, d);
        if self.unused.on() {
            self.mark_annotations(file, d);
        }
        match &def.kind {
            // An alias over a path of the block (`type Elem = et.Underlying`) is entered where it
            // stands, once the path's value is.
            DefKind::TypeAlias { rhs: Some(r), .. } if self.names_term_path(*r) => self.enter_local_alias(file, d),
            DefKind::TypeAlias { .. } => self.complete_local_alias(d),
            DefKind::Class(cls) => {
                let Some(&c) = self.def_classes.get(file.0 as usize, &d) else { return };
                if self.deps.is_some() {
                    self.deps_local_class(c);
                }
                let env = Arc::new(self.env.clone());
                self.set_anon_env(c, env.clone());
                let first = self.prog.exprs.len();
                // Its records and its nested classes' are settled in place before any publication
                // registers them (`settling_classes`, `settle_local_class`).
                self.settling_classes(|t| t.define_local_class(c, cls.kind, env, first, out));
            }
            DefKind::Val { pat, ty, rhs } => {
                let Some(rhs) = *rhs else {
                    if def.mods & mods::INCOMPLETE == 0 {
                        self.error(def.span, "a local val needs an initializer");
                        return;
                    }
                    // An incomplete val's initializer is unknown, not missing: its name stands,
                    // with the type it declares or the error type.
                    self.dependent_error(def.span, "a local val needs an initializer");
                    if pat.is_none() {
                        let declared = ty.map_or(ERROR, |t| self.resolve_type(t));
                        let kind = if def.mods & mods::MUTABLE != 0 { SymKind::Var } else { SymKind::Val };
                        let sym = self.new_local(def.name, kind, self.types.unannotated(declared), def.span);
                        self.bind_local(def.name, sym);
                    }
                    return;
                };
                if ast.default_inits.contains(&rhs) {
                    self.error_by(crate::source::Group::RefChecks, def.span, "Unbound placeholder parameter; incorrect use of _");
                }
                // A `for`'s alias in front of its first generator, which the parser makes a value of a block around
                // the expression (`Desugar.makeFor`'s rule 9): one that is a typed variable is the value definition
                // `val x: T = e`, as an alias after a generator is. (A block's own `val x: T = e` has no pattern.)
                if let (Some(p), None) = (*pat, ty) {
                    if let Some((name, binder, t)) = value_alias(ast, p) {
                        let declared = self.resolve_definition_type(t);
                        let (sym, init) = self.type_declared_local_val(name, 0, binder, false, t, declared, rhs);
                        if self.index.is_some() {
                            self.index_local_at(sym, binder);
                        }
                        self.note_def_at(sym, binder.start);
                        out.push(TStmt::Val(sym, init));
                        return;
                    }
                }
                let declared = ty.map(|t| self.resolve_type(t));
                if let Some(p) = *pat {
                    if declared.is_none() {
                        let kind = if def.mods & mods::MUTABLE != 0 { SymKind::Var } else { SymKind::Val };
                        if let Some(elems) = self.elementwise_tuple_val(p, rhs) {
                            for (name, ty, e, span) in elems {
                                self.type_binder_val(name, kind, def.mods & mods::LAZY, ty, e, span, out);
                            }
                            return;
                        }
                    }
                }
                // A plain value with its written type: the definition a `for`'s typed alias is too.
                if let (None, Some(t), Some(declared)) = (pat, ty, declared) {
                    let inferred = self.in_converted_body() && ast.inferred_types.binary_search(&t.0).is_ok();
                    if def.mods & (mods::LAZY | mods::INLINE) == 0 && !inferred {
                        let (sym, init) = self.type_declared_local_val(def.name, def.mods, def.span, ast.patdef_holders.contains(&d), *t, declared, rhs);
                        out.push(TStmt::Val(sym, init));
                        return;
                    }
                }
                let owners_depth = self.sites.owners.len();
                if let Some(p) = *pat {
                    let pat_span = self.cur_ast().pat_spans[p.idx()];
                    match self.single_binder(p, rhs) {
                        Some(name) => {
                            let span = self.binder_span(p, name).unwrap_or(pat_span);
                            self.sites.owners.push(SiteOwner::Binder(name, span));
                        }
                        None => self.sites.owners.push(SiteOwner::PatternTemp(pat_span)),
                    }
                }
                // The name is in scope in its own initialiser, where it needs a declared type.
                let early = if pat.is_none() && def.mods & mods::LAZY != 0 { self.def_syms.get(file.0 as usize, &d).copied() } else { None };
                if let Some(sym) = early {
                    self.sites.owners.push(SiteOwner::Sym(sym));
                }
                let sym = if early.is_some() { early } else { pat.is_none().then(|| self.enter_local_val(def.name, def.mods, def.span, ast.patdef_holders.contains(&d), declared, *ty)) };
                let inferred = ty.filter(|t| self.in_converted_body() && pat.is_none() && early.is_none() && ast.inferred_types.binary_search(&t.0).is_ok());
                // What its written type names is a type tree of the block (`written_paths`).
                if let (Some(t), None, true) = (ty, inferred, self.notes_type_trees()) {
                    for p in self.written_paths(*t, true) {
                        self.note_pending_tree(p);
                    }
                }
                // Its type's annotations, for the pickle (`ANNOTATEDtpt`).
                if let (Some(t), true) = (ty, self.capturing() && !ast.type_annots.is_empty()) {
                    self.capture_type_annotations(*t);
                }
                let outer_inline_val = std::mem::replace(&mut self.inline_val_rhs, def.mods & mods::INLINE != 0);
                let (init, mut ity) = match declared {
                    Some(t) if inferred.is_some() => {
                        let (init, ity) = self.type_inferred_val(rhs, t);
                        if ity != t {
                            let sig = self.value_sig(ity);
                            self.syms.sym_mut(sym.unwrap()).sig = Some(sig);
                        }
                        (init, ity)
                    }
                    Some(t) => (self.check_expr(rhs, t), t),
                    // An incomplete val's type is unknown unless declared, as a member's is: its
                    // body is typed for its own errors alone.
                    None if def.mods & mods::INCOMPLETE != 0 => (self.type_expr(rhs, None).0, ERROR),
                    None => {
                        let (te, t) = self.type_expr(rhs, None);
                        let (te, t) = self.apply_inferred_context(rhs, te, t);
                        // A pattern definition's right side keeps its annotation for the pattern's
                        // checks, which read it on the type (`Checking.checkIrrefutable`); a val's
                        // inferred type drops it, as dotty's widening of an inferred type does.
                        let checked = pat.is_some() && self.has_runtime_checked(t);
                        let t = if checked { t } else { self.widen_annotated_singleton(t) };
                        let t = self.solve_inferred(t);
                        let t = if checked && !self.has_runtime_checked(t) { self.types.mk(Type::Annotated(t)) } else { t };
                        // A val of a primitive type its erased initializer gave holds the primitive.
                        (self.unbox_erased(te, t), t)
                    }
                };
                self.inline_val_rhs = outer_inline_val;
                if def.mods & mods::INLINE != 0 {
                    ity = self.check_inline_val(init, ity, declared.is_some(), rhs);
                    // One whose value is no constant at the definition is the expansion's to
                    // check and stand for its value (`Worker::walk_block`).
                    let kept = self.checks_inline_definition() && !matches!(self.types.get(ity), Type::Lit(_));
                    match (sym, kept) {
                        (Some(sym), false) => {
                            self.bind_inline_arg(sym, init, ity);
                        }
                        (Some(sym), true) => self.note_inline_val(sym),
                        (None, _) => {}
                    }
                }
                self.sites.owners.truncate(owners_depth);
                if let Some(sym) = sym {
                    self.syms.sym_mut(sym).initialising = false;
                }
                match (pat, sym) {
                    (Some(p), _) if def.mods & mods::LAZY != 0 => self.lazy_pattern_val(*p, rhs, init, ity, def.span, out),
                    (Some(p), _) => out.push(self.pattern_val(*p, rhs, init, ity, false)),
                    (None, Some(sym)) => {
                        if declared.is_none() {
                            // Its reference is the `TermRef`, which carries no annotation.
                            let sig = self.value_sig(self.types.unannotated(ity));
                            let mut s = self.syms.sym_mut(sym);
                            s.sig = Some(sig);
                            s.state().set(Completion::Done);
                            self.note_inferred_val(sym);
                        } else if inferred.is_some() && self.checks_inline_definition() {
                            self.note_pickle_inferred_val(sym);
                        }
                        out.push(TStmt::Val(sym, init));
                    }
                    (None, None) => {}
                }
            }
            DefKind::Fun(_) => {
                let Some(&sym) = self.def_syms.get(file.0 as usize, &d) else { return };
                if self.misplaced_abstract_member(Some(sym), def, false) {
                    return;
                }
                let sig = self.sig_arc(sym);
                if !self.fun_of_sym.contains_key(&sym) && !self.is_inline_callee(sym) {
                    let ret = sig.ret;
                    // A local def in the body of a member whose type is inferred is typed with
                    // that body: its plain inline calls wait for the member's expansion once the
                    // member's type is set, as the body's own calls and an inferred local def's do
                    // (`infer_body_then_expand`). dotty inlines no plain call in typer
                    // (`Inlines.needsInlining`), so a macro walking the class (macwire's eligible
                    // values) reads the member's type, not the recursion. The def's declared
                    // result type is what the member's inference reads of it, which no expansion
                    // in its body changes.
                    let outer = self.inferring_depth;
                    if outer != 0 && outer == self.body_depth {
                        self.inferring_depth = self.body_depth + 1;
                    }
                    self.type_body(sym, &sig, Some(ret));
                    self.inferring_depth = outer;
                } else if self.is_inline_callee(sym) {
                    self.check_local_inline_definition(sym);
                    self.type_local_inline_getters(sym, &sig);
                }
                if let Some(&f) = self.fun_of_sym.get(&sym) {
                    out.push(TStmt::Fun(f));
                }
            }
            DefKind::Given(g) => {
                let Some(alias) = g.alias else {
                    // A structural one without parameters is a local object, entered with the block.
                    // A local object, or a local class the given makes (`enter_local_given_class`).
                    if let Some(&c) = self.def_classes.get(file.0 as usize, &d) {
                        if self.deps.is_some() {
                            self.deps_local_class(c);
                        }
                        // Its body sees the block as it stands here, as a local object's does.
                        let env = Arc::new(self.env.clone());
                        self.set_anon_env(c, env.clone());
                        let first = self.prog.exprs.len();
                        self.settling_classes(|t| t.define_local_class(c, ast::ClassKind::Object, env, first, out));
                    }
                    return;
                };
                // A given with parameters is the local method the block entered: typed as a local def is.
                if !g.clauses.is_empty() || !g.tparams.is_empty() {
                    let Some(&sym) = self.def_syms.get(file.0 as usize, &d) else { return };
                    let sig = self.sig_arc(sym);
                    if !self.fun_of_sym.contains_key(&sym) && !self.is_inline_callee(sym) {
                        let ret = sig.ret;
                        let outer = self.inferring_depth;
                        if outer != 0 && outer == self.body_depth {
                            self.inferring_depth = self.body_depth + 1;
                        }
                        self.type_body(sym, &sig, Some(ret));
                        self.inferring_depth = outer;
                    } else if self.is_inline_callee(sym) {
                        self.check_local_inline_definition(sym);
                        self.type_local_inline_getters(sym, &sig);
                    }
                    if let Some(&f) = self.fun_of_sym.get(&sym) {
                        out.push(TStmt::Fun(f));
                    }
                    return;
                }
                let ty = self.resolve_type(g.ty);
                // An `inline given`, transparent or not, is an inline method (dotty's
                // `Parsers.givenDef`, 4578-4588: a `DefDef` where the alias is inline, a given
                // method), expanded at each use by the inliner as any local inline method is; it has
                // no value of its own.
                if def.mods & mods::INLINE != 0 {
                    // As any inline method in an inline method's body (`PrepareInlineable.checkInlineMethod`).
                    if self.checks_inline_definition() {
                        self.error(def.span, "Implementation restriction: nested inline methods are not supported");
                    }
                    let sym = self.new_local(def.name, SymKind::Def, ty, def.span);
                    {
                        let mut info = self.syms.sym_mut(sym);
                        info.mods |= mods::GIVEN | (def.mods & (mods::INLINE | mods::TRANSPARENT | mods::ANONYMOUS));
                        info.def = Some(d);
                    }
                    // The block's definition, which its capture records for the products.
                    self.def_syms.insert(self.env.file.0 as usize, d, sym);
                    self.bind_local(def.name, sym);
                    self.bind_given(sym);
                    self.check_local_inline_definition(sym);
                    return;
                }
                let sym = self.new_local(def.name, SymKind::Val, ty, def.span);
                self.syms.sym_mut(sym).mods |= mods::LAZY | mods::GIVEN | (def.mods & mods::ANONYMOUS);
                self.bind_local(def.name, sym);
                self.bind_given(sym);
                let outer_defining = self.defining.replace(sym);
                self.sites.owners.push(SiteOwner::Sym(sym));
                let init = self.check_expr(alias, ty);
                self.sites.owners.pop();
                self.defining = outer_defining;
                out.push(TStmt::Val(sym, init));
            }
        }
    }

    /// A given definition's point as dotty's tree has it: the first word after its `given` keyword, the name or an
    /// anonymous given's clause (`given (using n: Int): String`), where the definition's span starts at the keyword.
    fn given_point(&self, file: FileId, span: crate::source::Span) -> crate::source::Span {
        let text = &self.source(file).text;
        let (start, end) = (span.start as usize, (span.end as usize).min(text.len()));
        let Some(slice) = text.get(start..end) else { return span };
        let Some(k) = slice.find("given") else { return span };
        let after = k + "given".len();
        let skip = slice[after..].len() - slice[after..].trim_start().len();
        crate::source::Span { start: (start + after + skip) as u32, end: span.end }
    }

    /// `val (a, b) = (x, y)` over plain or typed binders is `val a = x; val b = y`, as scalac
    /// desugars it: the elements, each with the binder's declared type.
    fn elementwise_tuple_val(
        &mut self,
        pat: ast::PatId,
        rhs: ExprId,
    ) -> Option<Vec<(Name, Option<TypeId>, ExprId, Span)>> {
        let ast = self.cur_ast();
        let (Pat::Tuple(ps), Expr::Tuple(es)) = (ast.pat(pat), ast.expr(rhs)) else { return None };
        let (ps, es) = (ast.pat_list(ps), ast.expr_list(es));
        if ps.len() != es.len() || es.iter().any(|&e| matches!(ast.expr(e), Expr::NamedArg(..))) {
            return None;
        }
        let mut elems = Vec::with_capacity(ps.len());
        for (&p, &e) in ps.iter().zip(es) {
            let (name, ty) = match ast.pat(p) {
                Pat::Bind(n, None) => (n, None),
                Pat::Typed(inner, t) => match ast.pat(inner) {
                    Pat::Bind(n, None) => (n, Some(t)),
                    _ => return None,
                },
                _ => return None,
            };
            elems.push((name, ty, e, ast.pat_spans[p.idx()]));
        }
        Some(elems.into_iter().map(|(n, t, e, s)| (n, t.map(|t| self.resolve_type(t)), e, s)).collect())
    }

    fn type_binder_val(
        &mut self,
        name: Name,
        kind: SymKind,
        lazy: u32,
        declared: Option<TypeId>,
        rhs: ExprId,
        span: Span,
        out: &mut Vec<TStmt>,
    ) {
        self.sites.owners.push(SiteOwner::Binder(name, span));
        let (init, ity) = match declared {
            Some(t) => (self.check_expr(rhs, t), t),
            // A val of a primitive type its erased initializer gave holds the primitive, as a plain val does.
            None => {
                let (te, t) = self.type_expr(rhs, None);
                let t = self.solve_inferred(t);
                (self.unbox_erased(te, t), t)
            }
        };
        self.sites.owners.pop();
        let sym = self.new_local(name, kind, ity, span);
        self.syms.sym_mut(sym).mods |= lazy;
        self.bind_local(name, sym);
        // One the typer inferred, as dotty's desugaring of the tuple's element infers it.
        if declared.is_none() {
            self.note_inferred_val(sym);
        }
        out.push(TStmt::Val(sym, init));
    }

    /// The one variable of a pattern val that scalac lowers to a plain val of that name
    /// (`val Some(x) = e` is `val x = e match { case Some(x) => x }`); a tuple of binders and
    /// wildcards counts the wildcards, as scalac's tuple optimisations do.
    fn single_binder(&self, pat: ast::PatId, rhs: ExprId) -> Option<Name> {
        let ast = self.cur_ast();
        if let (Pat::Tuple(ps), false) = (ast.pat(pat), ast.is_unchecked(rhs)) {
            let plain = ast.pat_list(ps).iter().all(|&p| match ast.pat(p) {
                Pat::Wildcard | Pat::Bind(_, None) => true,
                Pat::Typed(inner, _) => matches!(ast.pat(inner), Pat::Wildcard | Pat::Bind(_, None)),
                _ => false,
            });
            if plain {
                return None;
            }
        }
        let mut names = Vec::new();
        self.pattern_binders(pat, &mut names);
        match names[..] {
            [n] => Some(n),
            _ => None,
        }
    }

    fn binder_span(&self, pat: ast::PatId, name: Name) -> Option<Span> {
        let ast = self.cur_ast();
        match ast.pat(pat) {
            Pat::Bind(n, _) if n == name => Some(ast.pat_spans[pat.idx()]),
            Pat::Bind(_, Some(inner)) | Pat::Typed(inner, _) | Pat::Rest(inner) => self.binder_span(inner, name),
            Pat::Ctor(_, ps) | Pat::Tuple(ps) => ast.pat_list(ps).iter().find_map(|&p| self.binder_span(p, name)),
            _ => None,
        }
    }

    fn pattern_binders(&self, pat: ast::PatId, out: &mut Vec<Name>) {
        let ast = self.cur_ast();
        match ast.pat(pat) {
            Pat::Bind(n, inner) => {
                if !out.contains(&n) {
                    out.push(n);
                }
                if let Some(inner) = inner {
                    self.pattern_binders(inner, out);
                }
            }
            Pat::Typed(inner, _) | Pat::Rest(inner) | Pat::NamedField(_, inner) => self.pattern_binders(inner, out),
            Pat::Ctor(_, ps) | Pat::Tuple(ps) | Pat::Interp(_, _, ps) => {
                for &p in ast.pat_list(ps) {
                    self.pattern_binders(p, out);
                }
            }
            Pat::Wildcard | Pat::Lit(_) | Pat::StableId(_) | Pat::Alt(_) | Pat::Quote(_) | Pat::QuoteType(_) | Pat::Error => {}
        }
    }

    /// Whether a `T @RuntimeChecked` written with the annotation's class path `class` names
    /// `scala.annotation.internal.RuntimeChecked`, the path resolved where it is written: dotty's
    /// `Checking.checkIrrefutable` tests the symbol `defn.RuntimeCheckedAnnot` (Definitions.scala
    /// 1081), not the name. `None`, a type read from TASTy, was checked by its full name there.
    pub(super) fn runtime_checked_annot(&mut self, class: Option<crate::ast::TyExprId>) -> bool {
        let Some(path) = class else { return true };
        self.annotation_class(path).is_some_and(|k| self.class_path(k) == "scala.annotation.internal.RuntimeChecked")
    }

    /// The class an annotation's path names (`annotation_type_class`), what it reports dropped.
    pub(super) fn annotation_class(&mut self, path: crate::ast::TyExprId) -> Option<ClassId> {
        let mark = self.diags.items.len();
        let resolved = self.resolve_type_ctor(path);
        self.drop_reported_since(mark);
        self.annotation_type_class(resolved)
    }

    /// `Annotations.annotClass` (Annotations.scala 18-20 at 3.8.4) of an annotation's type: its constructor's owner,
    /// `tree.tpe.typeSymbol` (Types.scala 617-623), the class a class reference names through its prefix (`outer.Ann`,
    /// an inner class selected through a path) and through the proxies: an applied type's constructor, an alias's
    /// right side, an annotated type's parent, a variable's instance. The source's annotation and the loader's
    /// pickled one take it alike.
    pub(super) fn annotation_type_class(&mut self, t: TypeId) -> Option<ClassId> {
        let t = self.dealias(t);
        match self.types.get(t) {
            Type::Class(k, _) | Type::Ctor(k) => Some(k),
            Type::Nested(_, class) | Type::Annotated(class) => self.annotation_type_class(class),
            _ => None,
        }
    }

    /// `pt.hasAnnotation(RuntimeCheckedAnnot)` (Types.scala 438-439) of a type as typed: the
    /// annotation at its top, through instantiated variables.
    #[inline]
    pub(super) fn has_runtime_checked(&mut self, t: TypeId) -> bool {
        self.annotated_under(t).is_some()
    }

    /// dotty's `widenSingletons` of an inferred type annotated at its top (Namer's `widenRhs`):
    /// an annotated singleton (`x.type @RuntimeChecked`, a constant's) is the singleton widened,
    /// the annotation dropped with the `dealias` it widens; another keeps its annotation (`def
    /// f(o: Option[Int]) = checked(o)` is `Option[Int] @RuntimeChecked`).
    #[inline]
    pub(super) fn widen_annotated_singleton(&mut self, t: TypeId) -> TypeId {
        match self.types.get(t) {
            Type::Annotated(_) | Type::Var(_) => self.widen_annotated_singleton_slow(t),
            _ => t,
        }
    }

    #[inline(never)]
    fn widen_annotated_singleton_slow(&mut self, t: TypeId) -> TypeId {
        let Some(u) = self.annotated_under(t) else { return t };
        let u = self.zonk(u);
        if self.types.is_path(u) {
            let w = self.widen_path(u);
            self.widen_lit(w)
        } else if matches!(self.types.get(u), Type::Lit(_)) {
            self.widen_lit(self.canon_head(u))
        } else {
            t
        }
    }

    /// The type of a join of branches (an `if`, a match, a `try` with handlers) where one carries
    /// the annotation, as dotty's type assignment joins them: `TypeComparer.lub` folded from
    /// `Nothing` (TypeAssigner.scala 429, 468, 479-481; TypeComparer.scala 2572-2614), keeping the
    /// operand that subsumes the other, a union of the parts that do not (`opt.runtimeChecked`
    /// and `opt2.runtimeChecked` are `(opt.type @RuntimeChecked) | (opt2.type @RuntimeChecked)`,
    /// whose parts a later annotated supertype subsumes). `None` where no branch is annotated:
    /// the typer's own join stands. A branch's operand is its type, a stable path's singleton
    /// where the branch is a path (dotty's `TermRef`, which teq types widened) and no ascription,
    /// whose type is the one written (TypeAssigner.scala 413).
    pub(super) fn annotated_join_type(&mut self, branches: &[(TExprId, TypeId, Option<ExprId>)]) -> Option<TypeId> {
        let mut any = false;
        let mut operands = Vec::with_capacity(branches.len());
        for &(b, ty, written) in branches {
            let op = self.join_operand(b, ty, written);
            any |= op.map_or(false, |o| o.ty != o.under);
            operands.push(op);
        }
        if !any {
            return None;
        }
        let mut acc: Vec<Operand> = Vec::new();
        for op in operands.into_iter().flatten() {
            acc = self.lub_parts(acc, op);
        }
        let mut parts = acc.into_iter();
        let first = parts.next()?;
        let mut t = first.ty;
        for p in parts {
            t = self.types.union_as(crate::types::UnionKind::Soft, t, p.ty);
        }
        Some(t)
    }

    /// A branch's operand, `None` for `Nothing` (`lub` drops a bottom operand).
    fn join_operand(&mut self, b: TExprId, ty: TypeId, written: Option<ExprId>) -> Option<Operand> {
        let z = self.zonk(ty);
        let (annotated, under) = match self.types.get(z) {
            Type::Annotated(u) => (true, u),
            _ => (false, z),
        };
        if self.deref_canonical(under) == NOTHING {
            return None;
        }
        let ascribed = written.map_or(false, |w| self.cur_ast().is_ascription(w));
        let under = if !annotated && !ascribed && !matches!(self.types.get(under), Type::Union(..)) {
            self.path_of(b).unwrap_or(under)
        } else {
            under
        };
        let singleton = self.types.is_path(under);
        let ty = if annotated { z } else { under };
        Some(Operand { ty, under, singleton })
    }

    /// `lub(acc, next)` with `acc` the parts of a union (none: `Nothing`): an operand conforming
    /// to a part leaves the union, the parts conforming to the operand drop out of it
    /// (TypeComparer.scala 2602-2612).
    fn lub_parts(&mut self, mut acc: Vec<Operand>, next: Operand) -> Vec<Operand> {
        match acc.len() {
            0 => vec![next],
            1 => match self.lub_operands(acc[0], next) {
                Some(j) => vec![j],
                None => {
                    acc.push(next);
                    acc
                }
            },
            _ => {
                for k in 0..acc.len() {
                    if self.operand_sub(next, acc[k]) {
                        return acc;
                    }
                }
                let mut kept = Vec::with_capacity(acc.len() + 1);
                for p in acc {
                    if !self.operand_sub(p, next) {
                        kept.push(p);
                    }
                }
                kept.push(next);
                kept
            }
        }
    }

    /// `lub(a, b)`'s operand kept, `None` for a union of the two: a singleton that conforms to
    /// the other gives way to it, two distinct singletons are a union, and a type the other
    /// conforms to stays.
    fn lub_operands(&mut self, a: Operand, b: Operand) -> Option<Operand> {
        if a.singleton && self.operand_sub(a, b) {
            return Some(b);
        }
        if b.singleton && self.operand_sub(b, a) {
            return Some(a);
        }
        if a.singleton && b.singleton {
            return None;
        }
        if self.operand_sub(b, a) {
            Some(a)
        } else if self.operand_sub(a, b) {
            Some(b)
        } else {
            None
        }
    }

    /// `a <: b` between two operands, frozen, the annotations seen through.
    fn operand_sub(&mut self, a: Operand, b: Operand) -> bool {
        if a.under == b.under {
            return true;
        }
        if b.singleton && !a.singleton {
            return false;
        }
        self.frozen_sub(a.under, b.under)
    }

    /// `val pat = rhs`: a pattern that can fail is a warning, unless the rhs is `: @unchecked`
    /// or of the type `.runtimeChecked` gives. A for-comprehension's alias (`alias`) takes
    /// `makePatDef`'s general match, as `makeFor` binds its pattern.
    fn pattern_val(&mut self, pat: ast::PatId, rhs: ExprId, init: TExprId, ity: TypeId, alias: bool) -> TStmt {
        let tp = self.type_pattern(pat, ity);
        self.check_tuple_components(pat, rhs, ity);
        let ast = self.cur_ast();
        if !ast.is_unchecked(rhs) && !self.has_runtime_checked(ity) {
            self.check_irrefutable(tp, pat, ity, Some(ast.expr_span(rhs)));
        }
        let form = if alias {
            PatDefForm::ForAlias
        } else if is_id_pattern(ast, pat) {
            PatDefForm::Id
        } else {
            match ast.patdef_tuple(pat, rhs) {
                Some((ast::PatDefTuple::Simple, _)) => PatDefForm::SimpleTuple,
                Some((ast::PatDefTuple::Matchable, _)) => PatDefForm::MatchableTuple,
                None => PatDefForm::General,
            }
        };
        TStmt::Pat(tp, init, form)
    }

    /// dotty's `MatchableTuple` component vals of a local pattern definition (`Ast::patdef_tuple`):
    /// a named, typed component is `val x: T = $1._i`, the element's type checked against `T`
    /// where the pattern closes, as the typing of that val reports it; the refutability check's
    /// exemption (`.runtimeChecked`) is none of it. A tuple literal's elements are checked
    /// against their types as the right side's are (`SimpleTuple`'s split).
    fn check_tuple_components(&mut self, pat: ast::PatId, rhs: ExprId, ity: TypeId) {
        let ast = self.cur_ast();
        let Some((ast::PatDefTuple::Matchable, components)) = ast.patdef_tuple(pat, rhs) else { return };
        if !components.iter().any(|c| c.name.is_some() && c.ty.is_some()) {
            return;
        }
        let Some(elems) = self.tuple_elements(ity) else { return };
        if elems.len() != components.len() {
            return;
        }
        let pat_span = ast.pat_spans[pat.idx()];
        let close = Span { start: pat_span.end.saturating_sub(1).max(pat_span.start), end: pat_span.end };
        for (i, c) in components.iter().enumerate() {
            let (Some(_), Some(written)) = (c.name, c.ty) else { continue };
            let mark = self.diags.items.len();
            let declared = self.resolve_type(written);
            self.drop_reported_since(mark);
            if declared == ERROR || elems[i] == ERROR {
                continue;
            }
            if !self.frozen_sub(elems[i], declared) {
                let (found, required) = self.show_pair(elems[i], declared);
                self.error(close, mismatch_message(&found, &required, &Default::default()));
            }
        }
    }

    /// `lazy val (a, b) = e`, dotty's `makePatDef` for a lazy definition: a lazy holder of
    /// `e match { case (a, b) => (a, b) }` and a lazy val per variable reading its element, a
    /// lone variable being the match itself, so that `e` and the match run once, at the first
    /// read of any of them.
    fn lazy_pattern_val(&mut self, pat: ast::PatId, rhs: ExprId, init: TExprId, ity: TypeId, span: Span, out: &mut Vec<TStmt>) {
        self.check_tuple_components(pat, rhs, ity);
        let mark = match self.env.frames.last() {
            Some(Frame::Locals { names, .. }) => names.len(),
            _ => 0,
        };
        let tp = self.type_pattern(pat, ity);
        let ast = self.cur_ast();
        if !ast.is_unchecked(rhs) && !self.has_runtime_checked(ity) {
            self.check_irrefutable(tp, pat, ity, Some(ast.expr_span(rhs)));
        }
        // The pattern's variables are the case's; the definitions bind their names.
        let binders: Vec<(Name, SymId)> = match self.env.frames.last_mut() {
            Some(Frame::Locals { names, .. }) => names.drain(mark.min(names.len())..).collect(),
            _ => Vec::new(),
        };
        let items: Vec<(TExprId, TypeId)> = binders
            .iter()
            .map(|&(_, b)| {
                let ty = self.syms.sym(b).sig.as_ref().map_or(ERROR, |s| s.ret);
                let e = self.prog.add(TExpr::Local(b));
                self.prog.set_type(e, ty);
                (e, ty)
            })
            .collect();
        let mut paths = Vec::with_capacity(items.len());
        let (value, value_ty) = self.pack_pattern_values(&items, span, &mut Vec::new(), &mut paths);
        let cases = self.prog.cases.push_slice(&[TCase { pat: tp, guard: None, body: value }]);
        let matched = self.prog.add(TExpr::Match(init, cases));
        self.prog.set_type(matched, value_ty);
        let define = |t: &mut Self, name: Name, ty: TypeId, at: Span, value: TExprId, out: &mut Vec<TStmt>| {
            let sym = t.new_local(name, SymKind::Val, ty, at);
            t.syms.sym_mut(sym).mods |= mods::LAZY;
            t.bind_local(name, sym);
            out.push(TStmt::Val(sym, value));
        };
        if let [(name, b)] = binders[..] {
            let at = self.syms.sym(b).span;
            define(self, name, value_ty, at, matched, out);
            return;
        }
        let holder = self.fresh_local("pat", value_ty, span);
        self.syms.sym_mut(holder).mods |= mods::LAZY;
        out.push(TStmt::Val(holder, matched));
        for ((&(name, b), &(_, ty)), path) in binders.iter().zip(&items).zip(paths) {
            let mut e = self.prog.add(TExpr::Local(holder));
            for (c, i) in path {
                let field = self.syms.class(c).ctor_syms.concat()[i];
                e = self.prog.add(TExpr::Field(e, field));
            }
            self.prog.set_type(e, ty);
            // The element's field erases to `Object` (`Tuple2._2: T2`): read as the variable's primitive,
            // unboxed, as `Erasure.Boxing.adaptToType` adapts the definition's right-hand side.
            let e = self.unbox_erased(e, ty);
            let at = self.syms.sym(b).span;
            define(self, name, ty, at, e, out);
        }
    }

    /// The tuple of `items` a lazy pattern's holder keeps, nested in tuples of at most 22
    /// elements, and for each item the classes and indices of the fields that read it.
    fn pack_pattern_values(&mut self, items: &[(TExprId, TypeId)], span: Span, at: &mut Vec<(ClassId, usize)>, paths: &mut Vec<Vec<(ClassId, usize)>>) -> (TExprId, TypeId) {
        match items {
            [] => (self.prog.add(TExpr::Unit), self.b.t_unit),
            [(e, t)] if at.is_empty() => {
                paths.push(Vec::new());
                (*e, *t)
            }
            _ => {
                // At most 22 groups, each one element or a tuple of its own.
                let groups: Vec<&[(TExprId, TypeId)]> = items.chunks(items.len().div_ceil(22)).collect();
                let c = self.tuple_class(groups.len());
                let mut values = Vec::with_capacity(groups.len());
                let mut tys = Vec::with_capacity(groups.len());
                for (i, g) in groups.into_iter().enumerate() {
                    at.push((c, i));
                    let (v, t) = match g {
                        [(e, t)] => {
                            paths.push(at.clone());
                            (*e, *t)
                        }
                        _ => self.pack_pattern_values(g, span, at, paths),
                    };
                    at.pop();
                    values.push(v);
                    tys.push(t);
                }
                // The ordinary construction, whose type arguments the products state.
                let (tuple, ty) = self.construct_tuple(&values, &tys, span);
                self.prog.set_type(tuple, ty);
                (tuple, ty)
            }
        }
    }

    /// `Typer.checkDeprecatedAssignmentSyntax` of `(a = v)`, the expression `e` where `SyntaxNotes::assignment_tuples`
    /// holds it: a migration warning whatever the version (`report.migrationWarning`), of the assignment
    /// in parentheses before 3.7 (`Parens(Assign(..))`), and of the named tuple of one element from 3.7
    /// where the assignment would type without an error, which it is typed for and dropped.
    #[cold]
    #[inline(never)]
    pub(super) fn check_assignment_syntax(&mut self, e: ExprId) {
        let ast = self.cur_ast();
        let Ok(i) = ast.notes.assignment_tuples.binary_search_by_key(&e, |&(x, ..)| x) else { return };
        let (_, assign, span) = ast.notes.assignment_tuples[i];
        let Expr::Assign(lhs, value) = ast.expr(assign) else { return };
        let Expr::Ident(name) = ast.expr(lhs) else { return };
        if matches!(ast.expr(e), Expr::NamedTuple(..)) {
            let mark = self.diags.items.len();
            let vars = self.snapshot();
            self.type_expr(assign, None);
            let failed = self.diags.items[mark..].iter().any(|d| !d.is_warning);
            self.drop_reported_since(mark);
            self.rollback(&vars);
            if failed {
                return;
            }
        }
        // The untyped value as dotty's printer shows it (`DeprecatedAssignmentSyntax`'s `$value`).
        let shown = super::tree_text::TreePrinter::new(ast, &self.source(self.env.file).text, self.interner).show(value);
        let msg = format!(
            "Deprecated syntax: since 3.7 this is interpreted as a named tuple with one element,\nnot as an assignment.\n\nTo assign a value, use curly braces: `{{{} = {}}}`.{}",
            self.name_str(name),
            shown,
            crate::source_version::rewrite_notice("This", "3.6-migration")
        );
        let w = crate::source::Warning { id: crate::warnings::id::DEPRECATED_ASSIGNMENT_SYNTAX, category: crate::warnings::Category::Migration, ..crate::source::Warning::plain() };
        self.warn_as(span, msg, w);
    }

    /// `e _` (`Migrations.typedAsFunction`): `e` typed against the expected function type, else against
    /// one of any arity (`AnyFunctionProto`), so that a method expands to its function value, one of `()`
    /// too. An `e` that does not expand and is no function is refused as Scala 2's syntax
    /// (`OnlyFunctionsCanBeFollowedByUnderscore`, `MigrationVersion.Scala2to3`), and the `_` is reported
    /// by the version (`FunctionUnderscore`), the same words whatever the arity.
    #[cold]
    #[inline(never)]
    fn type_as_function(&mut self, qual: ExprId, span: Span, expected: Option<TypeId>) -> (TExprId, TypeId) {
        let function = expected.filter(|&t| {
            let t = self.deref(t);
            self.is_defn_function_n_type(t)
        });
        let qual_span = self.cur_ast().expr_span(qual);
        let outer = std::mem::replace(&mut self.any_function, function.is_none().then_some(qual_span));
        // dotty's nested typer state, which the patch of a version migrating from 3.0 replaces.
        let mark = self.attempt();
        let (te, ty) = self.type_expr(qual, function);
        self.any_function = outer;
        let closure = match self.prog.expr(te) {
            TExpr::Lambda(..) => true,
            TExpr::Block(_, last) => matches!(self.prog.expr(last), TExpr::Lambda(..)),
            _ => false,
        };
        if closure {
            self.close(mark);
        } else {
            // No closure: the nested state is held apart while the operand is typed again, exploring and
            // without the function type (`recovered`), whose type, an erroneous one's included, is
            // judged; the state is committed after the report, its diagnostics after it.
            let nested = self.set_aside(mark);
            let explore = self.attempt();
            let (_, recovered) = self.type_expr(qual, None);
            self.retract(explore);
            let widened = self.widen_path(recovered);
            let widened = self.widen_lit(widened);
            let deref = self.deref(widened);
            // A message that would show an erroneous type says nothing beside the error that made it (dotty
            // drops such a message once an error is told: `Message.isNonSensical`).
            if deref != ERROR && !self.is_defn_function_type(deref) {
                let shown = self.show(widened);
                let msg = format!("Only function types can be followed by _ but the current expression has type {}", shown);
                let row = crate::source_version::Migration::Scala2to3;
                // `Scala2to3.needsPatch`: `x _` is typed as `() => x`, with or without `-rewrite`, the
                // nested state dropped.
                if row.needs_patch(self.cur_ast().source_version) {
                    drop(nested);
                    self.migration(row, span, msg, crate::warnings::id::ONLY_FUNCTIONS_CAN_BE_FOLLOWED_BY_UNDERSCORE);
                    self.sites.owners.push(SiteOwner::Lambda(span));
                    let typed = self.type_lambda(ListRef::EMPTY, qual, span, expected);
                    self.sites.owners.pop();
                    return typed;
                }
                self.migration(row, span, msg, crate::warnings::id::ONLY_FUNCTIONS_CAN_BE_FOLLOWED_BY_UNDERSCORE);
            }
            self.restore(nested);
        }
        let msg = format!(
            "The trailing ` _` for eta-expansion is unnecessary;\nthe compiler performs eta-expansion automatically, so you can write the function value directly instead.{}",
            crate::source_version::rewrite_notice("This construct", "3.4-migration")
        );
        self.migration(crate::source_version::Migration::FunctionUnderscore, span, msg, crate::warnings::NO_ID);
        (te, ty)
    }

    /// `Definitions.isFunctionNType` (Definitions.scala 1851), `isNonRefinedFunction` of the type with an `apply`
    /// refinement over a function type dropped (`Types.dropDependentRefinement`): `FunctionN` or `ContextFunctionN`
    /// itself, through an alias, not a subclass of one (`=:=`, `<:<`), an intersection or another refinement
    /// (`isRef(.., skipRefined = false)`). What `typedAsFunction` types `e _` against where it is expected.
    fn is_defn_function_n_type(&mut self, t: TypeId) -> bool {
        self.sync_arity_if_stale();
        let mut t = self.deref_alias(t);
        if let Some(parent) = self.named_fun_parent(t) {
            t = self.deref_alias(parent);
        }
        matches!(self.types.get(t), Type::Class(c, _) if self.is_function_class(c) || self.is_context_function_class(c))
    }

    /// `Definitions.isFunctionType` (1859): `isFunctionNType`, or a type deriving from `PolyFunction`, a polymorphic
    /// function type among them. What `typedAsFunction` takes an `e _` of where `e` expands to no closure.
    fn is_defn_function_type(&mut self, t: TypeId) -> bool {
        self.is_defn_function_n_type(t) || self.derives_poly_function_type(t)
    }

    /// `derivesFrom(defn.PolyFunctionClass)` (`Types.Type.derivesFrom`, Types.scala 283-316): its `loop` over the type
    /// (`derives_poly_function_walk`), `cls` being `PolyFunction`.
    fn derives_poly_function_type(&mut self, t: TypeId) -> bool {
        let poly = self.std_class("PolyFunction");
        self.derives_poly_function_walk(t, poly, &mut Vec::new())
    }

    /// `derivesFrom`'s `loop`: a polymorphic function type (`[A] => A => A`, dotty's `RefinedType` of `PolyFunction`, a
    /// proxy whose `underlying` is the class) derives; a class by its base types (`ClassDenotation.derivesFrom`); a match
    /// type by its bound or its reduction; an intersection by either side; a union by both, but a side that
    /// `isLowerBottomType` leaves the other; an abstract type, an applied one and any other proxy by its `superType`
    /// (`super_type`); anything else not. `path` holds the types the walk is within: one met again on it is a cyclic
    /// bound, which dotty refuses where it is defined (`CyclicReference`) and which derives nothing.
    fn derives_poly_function_walk(&mut self, t: TypeId, poly: Option<ClassId>, path: &mut Vec<TypeId>) -> bool {
        let t = self.deref(t);
        if path.contains(&t) {
            return false;
        }
        path.push(t);
        let derives = match self.types.get(t) {
            Type::Poly(..) => true,
            Type::Class(..) => poly.is_some_and(|c| self.base_type(t, c).is_some()),
            Type::Match(..) => {
                let bound = self.match_bound(t);
                self.derives_poly_function_walk(bound, poly, path) || self.reduce_head(t).is_some_and(|r| self.derives_poly_function_walk(r, poly, path))
            }
            Type::Inter(a, b) => self.derives_poly_function_walk(a, poly, path) || self.derives_poly_function_walk(b, poly, path),
            Type::Union(a, b, _) => {
                if self.is_lower_bottom_type(a, poly) {
                    self.derives_poly_function_walk(b, poly, path)
                } else if self.is_lower_bottom_type(b, poly) {
                    self.derives_poly_function_walk(a, poly, path)
                } else {
                    self.derives_poly_function_walk(a, poly, path) && self.derives_poly_function_walk(b, poly, path)
                }
            }
            // A `TypeVar`'s `underlying`, its origin's bounds in the constraint: their intersection, a side each.
            Type::Var(v) => self.upper_bounds_through_vars(v).into_iter().any(|u| self.derives_poly_function_walk(u, poly, path)),
            _ => self.super_type(t).is_some_and(|u| self.derives_poly_function_walk(u, poly, path)),
        };
        path.pop();
        derives
    }

    /// `isLowerBottomType` (Types.scala 285-288): `isBottomType`, and `Nothing` or a class `cls` that is neither
    /// `Nothing` nor a value class (`PolyFunction`, unless the std declared it extending `AnyVal`).
    fn is_lower_bottom_type(&mut self, t: TypeId, poly: Option<ClassId>) -> bool {
        self.is_bottom_type(t) && (self.has_bottom_class(t, Bottom::Nothing, &mut Vec::new()) || !self.poly_function_is_value_class(poly))
    }

    /// `ClassDenotation.isValueClass` (SymDenotations.scala 2102) of `PolyFunction`: a class deriving from `AnyVal`.
    fn poly_function_is_value_class(&mut self, poly: Option<ClassId>) -> bool {
        let Some(c) = poly else { return false };
        let ty = self.types.class(c, &[]);
        self.base_type(ty, self.b.any_val).is_some()
    }

    /// `isBottomType` (Types.scala 273-275): without explicit nulls (`SafeNulls`), which teq has not,
    /// `isBottomTypeAfterErasure` (277-279), `hasClassSymbol` of `Nothing` or of `Null`.
    fn is_bottom_type(&mut self, t: TypeId) -> bool {
        self.has_bottom_class(t, Bottom::Nothing, &mut Vec::new()) || self.has_bottom_class(t, Bottom::Null, &mut Vec::new())
    }

    /// `hasClassSymbol(cls)` (Types.scala 685-698) of `Nothing` or `Null`: a class reference by its symbol, an abstract
    /// type and any other proxy by its `superType` (`super_type`), an intersection by either side, a union by both;
    /// anything else not. A type met again on `path` is a cyclic bound, as in `derives_poly_function_walk`.
    fn has_bottom_class(&mut self, t: TypeId, bottom: Bottom, path: &mut Vec<TypeId>) -> bool {
        let t = self.deref(t);
        if path.contains(&t) {
            return false;
        }
        path.push(t);
        let has = match (self.types.get(t), bottom) {
            (Type::Nothing, Bottom::Nothing) => true,
            (Type::Nothing, Bottom::Null) | (Type::Class(..), Bottom::Nothing) => false,
            (Type::Class(c, _), Bottom::Null) => matches!(self.types.get(self.b.t_null), Type::Class(n, _) if n == c),
            (Type::Inter(a, b), _) => self.has_bottom_class(a, bottom, path) || self.has_bottom_class(b, bottom, path),
            (Type::Union(a, b, _), _) => self.has_bottom_class(a, bottom, path) && self.has_bottom_class(b, bottom, path),
            (Type::Var(v), _) => self.upper_bounds_through_vars(v).into_iter().any(|u| self.has_bottom_class(u, bottom, path)),
            _ => self.super_type(t).is_some_and(|u| self.has_bottom_class(u, bottom, path)),
        };
        path.pop();
        has
    }

    /// dotty's `superType` of a type proxy (`TypeProxy.superType`, Types.scala 2193-2196: its `underlying`, the upper
    /// bound where that is a `TypeBounds`; `AppliedType.superType` 4742: an applied class constructor itself, an applied
    /// proxy's upper bound re-applied to the arguments), over teq's types: a type parameter's upper bound (a
    /// `TypeParamRef`'s bounds), a higher-kinded one's re-applied (`app_param_upper`), an abstract member's upper bound
    /// (a `TypeRef`'s `info`), an alias's expansion, a match type's bound (`MatchType.underlying`), a path's widening (a
    /// `TermRef`'s info), a literal's class (`ConstantType`), a refinement's parent (`RefinedType`), a recursive type's
    /// body (`RecType`), an annotated type's (`AnnotatedType`), a nested class's class. None of a type that is no proxy.
    pub(super) fn super_type(&mut self, t: TypeId) -> Option<TypeId> {
        match self.types.get(t) {
            Type::Param(p) => Some(self.syms.tparam(p).upper),
            Type::AppParam(p, args) => self.app_param_upper(p, args),
            Type::Alias(a, args) => self.alias_expansion(a, args),
            Type::Match(..) => Some(self.match_bound(t)),
            Type::Annotated(inner) => Some(inner),
            Type::Lit(_) => Some(self.widen_lit(t)),
            _ => self.dependent_underlying(t),
        }
    }

    // ---- for comprehensions ----

    pub fn type_for(&mut self, rest: ForRest, span: Span, expected: Option<TypeId>) -> (TExprId, TypeId) {
        let ast = self.cur_ast();
        let ForRest::Rest { idx, end, body, is_yield } = rest else {
            return (self.prog.add(TExpr::Unit), ERROR);
        };
        // The generator's `GenCheckMode` (`Parsers.generatorRest`'s by the version, a `case` generator's
        // `FilterAlways`), which each selection on it reads (`Desugar.makeFor`'s `rhsSelect` and `makeLambda`).
        let (pat, source, mut mode) = match ast.enumerators[idx as usize] {
            Enumerator::Gen(pat, source, m) => (pat, source, CheckMode::of(m)),
            Enumerator::CaseGen(pat, source) => (pat, source, CheckMode::FilterAlways),
            _ => {
                self.error_by(crate::source::Group::Parser, span, "a for expression has to start with a generator");
                return (self.prog.add(TExpr::Unit), ERROR);
            }
        };
        let (mut recv, mut recv_ty) = self.type_expr(source, None);
        let mut next = idx + 1;
        // `rhsSelect` of the first selection on the generator, whichever it is.
        (recv, recv_ty) = self.for_rhs_select(recv, recv_ty, mode, pat, source, span);
        let mut binder = lambda_binder(mode, pat);
        // Scala 3.8's for comprehensions (`SourceVersion.enablesBetterFors`): aliases before a
        // generator or the end go into the lambda that binds them, and a trailing `map` of the
        // generator's own pattern is left out; before, every run of aliases is packed with the
        // element by a `map` of its own (`makeFor`'s `TupleN(P, P_1, ... P_N)`).
        let better = ast.source_version.is_at_least(crate::source_version::SourceVersion::V3_8);
        // `TuplingMigrationForMap` (Desugar.scala 2345): the better path's application of a generator followed by
        // more than one alias, which go into its lambda.
        let tupling;
        loop {
            while next < end {
                let Enumerator::Guard(g) = ast.enumerators[next as usize] else { break };
                let lists = vec![ArgList {
                    args: vec![ArgSrc::ForLambda(binder, ForRest::Guard(g))],
                    using: false,
                    span,
                    fun: ArgList::NO_FUN,
                }];
                let (r, t) = self.apply_member(recv, recv_ty, names::WITH_FILTER, None, lists, span, None);
                recv = r;
                recv_ty = t;
                next += 1;
                // The guard's `GenFrom(pat, filtered, mode)` (Desugar.scala 2353-2363), whose next selection's
                // `rhsSelect` filters the pattern again under `FilterAlways`; past packed aliases its pattern is
                // their tuple's, which `Ignore` never filters.
                mode = mode.after_guard(better);
                if !matches!(binder, ForBinder::Unpack(_)) {
                    binder = lambda_binder(mode, pat);
                    (recv, recv_ty) = self.for_rhs_select(recv, recv_ty, mode, pat, source, span);
                }
            }
            // Value definitions followed by a guard travel along with the element.
            let mut val_end = next;
            while val_end < end && matches!(ast.enumerators[val_end as usize], Enumerator::Val(..)) {
                val_end += 1;
            }
            let guard_follows =
                val_end > next && val_end < end && matches!(ast.enumerators[val_end as usize], Enumerator::Guard(_));
            // `makeFor`'s guard of the better path (Desugar.scala 2336-2338): no alias of a pattern that
            // `isNestedGivenPattern`, which goes packed with the element as before 3.8.
            let better_path = better && !nested_given_alias(ast, next..val_end);
            if !guard_follows && (better_path || val_end == next) {
                tupling = better_path && val_end - next > 1;
                break;
            }
            let pack = ForRest::Pack { idx: next, end: val_end };
            let lists = vec![ArgList { args: vec![ArgSrc::ForLambda(binder, pack)], using: false, span, fun: ArgList::NO_FUN }];
            let (r, t) = self.apply_member(recv, recv_ty, names::MAP, None, lists, span, None);
            recv = r;
            recv_ty = t;
            binder = ForBinder::Unpack(self.for_packs.len() as u32 - 1);
            // `GenFrom(makeTuple(allpats), rhs1, GenCheckMode.Ignore)` (Desugar.scala 2354).
            mode = CheckMode::Ignore;
            next = val_end;
        }
        let has_more_generators = (next..end)
            .any(|i| matches!(ast.enumerators[i as usize], Enumerator::Gen(..) | Enumerator::CaseGen(..)));
        let method = match (is_yield, has_more_generators) {
            (false, _) => names::FOREACH,
            (true, true) => names::FLAT_MAP,
            (true, false) => names::MAP,
        };
        let inner = ForRest::Rest { idx: next, end, body, is_yield };
        let lists = vec![ArgList { args: vec![ArgSrc::ForLambda(binder, inner)], using: false, span, fun: ArgList::NO_FUN }];
        let exp = if is_yield { expected } else { None };
        // Scala 3.8 leaves out a trailing `map` whose body is the generator's own pattern, or
        // `()` over `Unit` elements: the call is still typed, and the generator stands for it
        // when it has the call's type.
        // `markTrailingMap` (Desugar.scala 2313-2319): not after a guard's `Filtered`, whose `withFilter` result types differ.
        let last = better && method == names::MAP && next == end && mode != CheckMode::Filtered;
        // `deepEquals(gen.pat, body) || deepEquals(body, Tuple(Nil))` (Desugar.scala 2317), of the generator's
        // pattern whatever its lambda; a packed tuple (`Unpack`) holds a nested given here, which no body equals.
        let identity = last && matches!(binder, ForBinder::Pat(p) | ForBinder::CasePat(p) | ForBinder::Always(p) if deep_equals(ast, p, body));
        let unit = last && unsplice(ast, body).is_some_and(|e| matches!(ast.expr(e), Expr::UnitLit));
        if identity || unit || tupling {
            let outer = self.for_map_watch.replace(Box::default());
            let (te, ty) = self.apply_member(recv, recv_ty, method, None, lists, span, exp);
            let watch = std::mem::replace(&mut self.for_map_watch, outer).unwrap_or_default();
            if tupling {
                self.warn_tupling_migration(te, recv, recv_ty, &watch, span);
            }
            if identity || unit {
                // An inline `map` expands after the typing of its site (`expand_pending`), as dotty's after
                // `DropForMap`'s phase reads the `Inlined` node (`transformInlined`): the call carries the mark.
                if self.is_pending_call(te) {
                    self.mark_pending_for_map(te, recv, recv_ty, watch);
                    return (te, ty);
                }
                return self.drop_for_map(te, ty, recv, recv_ty, &watch).unwrap_or((te, ty));
            }
            return (te, ty);
        }
        self.apply_member(recv, recv_ty, method, None, lists, span, exp)
    }

    /// `DropForMap.transformApply`'s first part (DropForMap.scala 34-48), the consumer of `TuplingMigrationForMap`:
    /// the application `te` stripped of its applications (`stripApplies`) to a selection `Select(coll, _)`, a
    /// method's call on a receiver (an extension's call is an `Ident` or its object's selection, which teq's call
    /// node does not tell apart: none); where `coll`'s members named `map` (`nonPrivateMember(nme.map)`: no private
    /// one) are overloaded and their final result types (`finalResultType`) are not all the first's (`=:=`), the
    /// warning at the application, with no message id.
    fn warn_tupling_migration(&mut self, te: TExprId, recv: TExprId, recv_ty: TypeId, watch: &super::apply::ForMapWatch, span: Span) {
        let TExpr::CallMethod(coll, sym, _) = self.prog.expr(te) else { return };
        if self.syms.sym(sym).is_extension {
            return;
        }
        let Some(coll_ty) = self.for_map_node_type(coll, recv, recv_ty, watch) else { return };
        let Some((m, owner_ty)) = self.find_member(coll_ty, names::MAP) else { return };
        let Some(alts) = self.syms.alternatives(m).map(|a| a.to_vec()) else { return };
        let subst = self.owner_subst(owner_ty);
        let mut finals: Vec<TypeId> = Vec::with_capacity(alts.len());
        for a in alts {
            if self.syms.sym(a).mods & mods::PRIVATE == 0 {
                let ret = self.sig_of(a).ret;
                finals.push(self.types.subst(ret, &subst));
            }
        }
        if finals.len() < 2 {
            return;
        }
        let head = finals[0];
        if !finals[1..].iter().all(|&t| self.is_same_type(t, head)) {
            self.warn_as(span, "For comprehension with multiple val assignments may change result type in 3.8", crate::source::Warning::plain().by(crate::source::Group::RefChecks));
        }
    }

    /// `DropForMap.transformApply` 49-60 and `transformInlined` 66-90, a trailing `map` that `markTrailingMap`
    /// marks, decided where teq types it: the call `te` of type `ty`, `Unmapped`, gives the receiver `f` (an
    /// extension's first argument, `args.head`) where `f.tpe.widen =:= tree.tpe`, else the argument `r` of `f`'s
    /// conversion (`Converted`) where `r.tpe =:= tree.tpe`; otherwise none, the call kept. An expansion of an inline
    /// `map` is `transform_inlined_map`'s. `f`'s and `r`'s types are those `type_for` and the conversions gave them
    /// (`for_map_node_type`).
    fn drop_for_map(&mut self, te: TExprId, ty: TypeId, recv: TExprId, recv_ty: TypeId, watch: &super::apply::ForMapWatch) -> Option<(TExprId, TypeId)> {
        if let Some(inlined) = watch.inlined.iter().rev().find(|i| i.expansion == te) {
            return self.transform_inlined_map(te, ty, inlined, recv, recv_ty, watch);
        }
        let (f0, sym, args) = match self.prog.expr(te) {
            TExpr::CallMethod(r, s, a) => (Some(r), s, a),
            TExpr::CallStatic(s, a) => (None, s, a),
            _ => return None,
        };
        let args = self.prog.expr_list(args).to_vec();
        let f = self.unmapped(f0, sym, &args)?;
        if let Some(f_ty) = self.for_map_node_type(f, recv, recv_ty, watch) {
            let widened = self.widen_type(f_ty);
            if self.is_same_type(widened, ty) {
                return Some((f, f_ty));
            }
        }
        let r = self.converted(f)?;
        let r_ty = self.for_map_node_type(r, recv, recv_ty, watch)?;
        self.is_same_type(r_ty, ty).then_some((r, r_ty))
    }

    /// `DropForMap.transformInlined` (DropForMap.scala 66-90): the expansion `te` of the inline `map` call
    /// `inlined`, its call `Unmapped`. Where `f.tpe.widen =:= expansion.tpe`, the first binding whose right side is
    /// `f` (`sameTree`: teq binds the receiver's or the argument's node itself, `TStmt::Val(proxy, f)`), and a
    /// reference to its proxy in the expansion (`find` of `Inlined(Thicket(Nil), Nil, Ident(vd.name))` of the
    /// binding's symbol, teq's `TExpr::Local(proxy)`): the expansion replaced by that reference, the bindings kept.
    /// The bindings and references are those teq's inliner makes, which keeps a once-referenced elideable binding
    /// (`dropUnusedDefs` integrates it) and names the receiver's proxy alike for `this` and a member of it
    /// (`inlinedFromOutside` wraps the first alone): the report's departures. Else `Converted(r)` with
    /// `r.tpe =:= expansion.tpe`: the expansion replaced by `r`, the bindings kept. Any search failing, the
    /// expansion stays (none).
    pub(super) fn transform_inlined_map(
        &mut self,
        te: TExprId,
        ty: TypeId,
        inlined: &super::apply::ForMapInlined,
        recv: TExprId,
        recv_ty: TypeId,
        watch: &super::apply::ForMapWatch,
    ) -> Option<(TExprId, TypeId)> {
        let f = self.unmapped(inlined.recv, inlined.sym, &inlined.args)?;
        let (stmts, body) = match self.prog.expr(te) {
            TExpr::Block(l, body) => (self.prog.stmt_list(l).to_vec(), body),
            _ => (Vec::new(), te),
        };
        let same = self.for_map_node_type(f, recv, recv_ty, watch).is_some_and(|f_ty| {
            let widened = self.widen_type(f_ty);
            self.is_same_type(widened, ty)
        });
        let result = if same {
            let proxy = stmts.iter().find_map(|&st| match st {
                TStmt::Val(p, rhs) if rhs == f => Some(p),
                _ => None,
            })?;
            let referenced = self.prog.descendants(body).any(|e| matches!(self.prog.expr(e), TExpr::Local(p) if p == proxy));
            if !referenced {
                return None;
            }
            self.prog.add(TExpr::Local(proxy))
        } else {
            let r = self.converted(f)?;
            let r_ty = self.for_map_node_type(r, recv, recv_ty, watch)?;
            if !self.is_same_type(r_ty, ty) {
                return None;
            }
            r
        };
        if stmts.is_empty() {
            return Some((result, ty));
        }
        let l = self.prog.stmts.push_slice(&stmts);
        Some((self.prog.add(TExpr::Block(l, result)), ty))
    }

    /// `DropForMap.Unmapped` (DropForMap.scala 102-121) with `Lambda` and `MapCall` (123-139), over teq's call of
    /// `sym` on `recv` with the flattened arguments `args`, by the clauses of `sym`'s signature: from the last, the
    /// implicit and contextual ones passed over (an `Apply` whose method type `isImplicitMethod`); the next is the
    /// lambda's, exactly one argument, a closure of exactly one parameter (`Lambda(_ :: Nil, _)`); the clauses
    /// before it, leading using clauses among them, are `MapCall`'s. The receiver: an extension's (`Extension`) the
    /// first argument of the innermost application (`args.head`), its first clause's, else the selection's
    /// qualifier. teq's call is no method type (`MethodOrPoly`): a missing clause would have made a closure.
    fn unmapped(&mut self, recv: Option<TExprId>, sym: SymId, args: &[TExprId]) -> Option<TExprId> {
        let sig = self.sig_of(sym).clone();
        if sig.clauses.iter().map(|c| c.params.len()).sum::<usize>() != args.len() {
            return None;
        }
        let mut k = sig.clauses.len();
        while k > 0 && (sig.clauses[k - 1].is_using || sig.clauses[k - 1].is_implicit) {
            k -= 1;
        }
        let lambda_clause = k.checked_sub(1)?;
        if sig.clauses[lambda_clause].params.len() != 1 {
            return None;
        }
        let at: usize = sig.clauses[..lambda_clause].iter().map(|c| c.params.len()).sum();
        if !matches!(self.prog.expr(args[at]), TExpr::Lambda(params, _) if params.len == 1) {
            return None;
        }
        if self.syms.sym(sym).is_extension {
            // `MapCall`'s `args`: the innermost application's, none where the lambda's clause is the first.
            return if lambda_clause == 0 { None } else { args.first().copied() };
        }
        recv
    }

    /// `DropForMap.Converted` (DropForMap.scala 141-149): an application's innermost one (`Apply(fn @ Apply(_, _),
    /// _)` walked inward), of exactly one argument `r`, whose method is `Implicit` (an implicit conversion, an
    /// implicit class's, which teq writes as its class's `New`) or an `apply` of a class that derives from
    /// `Conversion` (`derivesFrom(defn.ConversionClass)`).
    fn converted(&mut self, f: TExprId) -> Option<TExprId> {
        let (args, conversion) = match self.prog.expr(f) {
            TExpr::CallStatic(c, a) | TExpr::CallMethod(_, c, a) => {
                let first = self.sig_of(c).clauses.first().map(|cl| cl.params.len());
                if first != Some(1) {
                    return None;
                }
                let info = self.syms.sym(c);
                let conversion = info.mods & mods::IMPLICIT != 0
                    || (info.name == names::APPLY
                        && match (info.owner, self.b.conversion) {
                            (Owner::Class(o), Some(conv)) => self.derives_from(o, conv),
                            _ => false,
                        });
                (a, conversion)
            }
            TExpr::New(class, a) => (a, self.syms.class(class).mods & mods::IMPLICIT != 0 && a.len == 1),
            _ => return None,
        };
        if !conversion {
            return None;
        }
        self.prog.expr_list(args).first().copied()
    }

    /// The type of a node of a comprehension's trailing application, its tree's (`tree.tpe`): a stable reference's
    /// path (an `Ident`'s or `Select`'s `TermRef`, `path_of`), else the receiver as `type_for` typed it or a
    /// conversion's application as it was committed (`ForMapWatch::conversions`); none of any other node, whose type
    /// a build that records none does not keep.
    fn for_map_node_type(&mut self, e: TExprId, recv: TExprId, recv_ty: TypeId, watch: &super::apply::ForMapWatch) -> Option<TypeId> {
        if let Some(path) = self.path_of(e) {
            return Some(path);
        }
        if e == recv {
            return Some(recv_ty);
        }
        watch.conversions.iter().rev().find(|&&(c, _)| c == e).map(|&(_, t)| t)
    }

    /// `TypeComparer.isSameType` (TypeComparer.scala 2463-2481): `NoType` on the left none; one type itself; a pair
    /// the outer comparisons from level 3 keep (`sames`); otherwise both subtype tests (teq's relation, `is_sub`)
    /// under `rollbackConstraintsUnless`: the constraints of a success kept, a failure's rolled back. teq's GADT
    /// facts are made by pattern typing alone, never by `is_sub`, so the trail holds what a comparison records.
    pub(super) fn is_same_type(&mut self, a: TypeId, b: TypeId) -> bool {
        if a == NO_TYPE {
            return false;
        }
        if a == b {
            return true;
        }
        if self.cmp.sames.as_ref().is_some_and(|m| m.get(&self.canon(a)) == Some(&self.canon(b))) {
            return true;
        }
        self.cmp.same_level += 1;
        let saved = if self.cmp.same_level >= 3 { Some(self.cmp.sames.replace(FxMap::default())) } else { None }; // dotty's startSameTypeTrackingLevel
        let mark = self.snapshot();
        let res = self.is_sub(a, b) && self.is_sub(b, a);
        if !res {
            self.rollback(&mark);
        }
        self.cmp.same_level -= 1;
        if let Some(saved) = saved {
            self.cmp.sames = saved;
        }
        if res {
            let (ub, ua) = (self.canon(b), self.canon(a));
            if let Some(m) = self.cmp.sames.as_mut() {
                m.insert(ub, ua);
            }
        }
        res
    }

    /// `rhsSelect`'s right side (Desugar.scala 2302-2305): the receiver `recv` with the pattern filter
    /// (`makePatFilter`, 2255-2260: `case pat => true; case _ => false`) where `needsNoFilter` does not hold of the
    /// generator in `mode`.
    fn for_rhs_select(&mut self, recv: TExprId, recv_ty: TypeId, mode: CheckMode, pat: ast::PatId, source: ExprId, span: Span) -> (TExprId, TypeId) {
        if needs_no_filter_in(self.cur_ast(), mode, pat, source) {
            return (recv, recv_ty);
        }
        let lists = vec![ArgList { args: vec![ArgSrc::ForLambda(ForBinder::Always(pat), ForRest::Filter)], using: false, span, fun: ArgList::NO_FUN }];
        self.apply_member(recv, recv_ty, names::WITH_FILTER, None, lists, span, None)
    }


    /// `y = rhs` in a for comprehension is a val named `y` to a macro in `rhs`.
    fn type_for_val(&mut self, pat: ast::PatId, value: ExprId) -> (TExprId, TypeId) {
        let ast = self.cur_ast();
        let binder = match ast.pat(pat) {
            Pat::Typed(inner, _) => ast.pat(inner),
            other => other,
        };
        let owners_depth = self.sites.owners.len();
        let pat_span = ast.pat_spans[pat.idx()];
        match binder {
            Pat::Bind(name, None) => self.sites.owners.push(SiteOwner::Binder(name, pat_span)),
            _ => self.sites.owners.push(SiteOwner::PatternTemp(pat_span)),
        }
        let (init, ity) = self.type_expr(value, None);
        self.sites.owners.truncate(owners_depth);
        (init, self.solve_inferred(ity))
    }

    /// Types the body of a synthesized for-comprehension lambda.
    pub fn type_for_rest(&mut self, rest: ForRest, span: Span, expected: Option<TypeId>) -> (TExprId, TypeId) {
        let ast = self.cur_ast();
        match rest {
            ForRest::Guard(g) => (self.check_expr(g, self.b.t_boolean), self.b.t_boolean),
            ForRest::Filter => (self.prog.add(TExpr::Bool(true)), self.b.t_boolean),
            ForRest::Pack { idx, end } => {
                let mut stmts = Vec::new();
                for i in idx..end {
                    let Enumerator::Val(pat, value) = ast.enumerators[i as usize] else { continue };
                    let (init, ity) = self.type_for_val(pat, value);
                    stmts.push(match ast.pat(pat) {
                        Pat::Bind(name, None) => {
                            let sym = self.new_local(name, SymKind::Val, ity, span);
                            if self.index.is_some() {
                                self.index_local_at(sym, ast.pat_spans[pat.idx()]);
                            }
                            self.note_def_at(sym, ast.pat_spans[pat.idx()].start);
                            self.bind_local(name, sym);
                            TStmt::Val(sym, init)
                        }
                        _ => self.pattern_val(pat, value, init, ity, true),
                    });
                }
                let base = self.for_bases.last().copied().unwrap_or(0);
                let mut vars: Vec<(Name, SymId)> = Vec::new();
                for frame in &self.env.frames[base..] {
                    if let Frame::Locals { names, .. } = frame {
                        for &(n, s) in names {
                            vars.retain(|&(existing, _)| existing != n);
                            vars.push((n, s));
                        }
                    }
                }
                let mut items = Vec::with_capacity(vars.len());
                let mut pack = Vec::with_capacity(vars.len());
                for (n, s) in vars {
                    let ty = self.sig_of(s).ret;
                    let given = self.syms.sym(s).mods & mods::GIVEN != 0;
                    pack.push((n, self.solve_in(ty), given, s));
                    items.push(self.prog.add(TExpr::Local(s)));
                }
                let tuple = if self.capturing() { self.pack_tuple(&pack) } else { None };
                self.for_packs.push(pack);
                let l = self.prog.list(&items);
                let packed = self.prog.add(TExpr::ArrayLit(l));
                if let Some(t) = tuple {
                    self.capture_form(packed, Form::Pack(t));
                }
                let sl = self.prog.stmts.push_slice(&stmts);
                (self.prog.add(TExpr::Block(sl, packed)), ANY)
            }
            ForRest::Rest { idx, end, body, .. } if idx == end => self.type_expr_adapted(body, expected),
            ForRest::Rest { idx, end, body, is_yield } => match ast.enumerators[idx as usize] {
                Enumerator::Gen(..) | Enumerator::CaseGen(..) => self.type_for(rest, span, expected),
                Enumerator::Val(pat, value) => {
                    self.push_scope();
                    let stmt = match value_alias(ast, pat) {
                        // An alias that is a typed variable is the value definition `val x: T = e` (`Desugar.makeFor`'s
                        // `makeIdPat` keeps it, `makePatDef` makes its `IdPattern` a `ValDef`): typed as a block's is,
                        // its type read as a type where the parser read a pattern's.
                        Some((name, binder, ty)) => {
                            let declared = self.resolve_definition_type(ty);
                            let (sym, init) = self.type_declared_local_val(name, 0, binder, false, ty, declared, value);
                            if self.index.is_some() {
                                self.index_local_at(sym, binder);
                            }
                            self.note_def_at(sym, binder.start);
                            TStmt::Val(sym, init)
                        }
                        None => {
                            let (init, ity) = self.type_for_val(pat, value);
                            match ast.pat(pat) {
                                Pat::Bind(name, None) => {
                                    let sym = self.new_local(name, SymKind::Val, ity, span);
                                    if self.index.is_some() {
                                        self.index_local_at(sym, ast.pat_spans[pat.idx()]);
                                    }
                                    self.bind_local(name, sym);
                                    TStmt::Val(sym, init)
                                }
                                _ => self.pattern_val(pat, value, init, ity, true),
                            }
                        }
                    };
                    let inner = ForRest::Rest { idx: idx + 1, end, body, is_yield };
                    let (tb, ty) = self.type_for_rest(inner, span, expected);
                    self.pop_scope();
                    let l = self.prog.stmts.push_slice(&[stmt]);
                    (self.prog.add(TExpr::Block(l, tb)), ty)
                }
                Enumerator::Guard(_) => {
                    self.error_by(crate::source::Group::Own, span, "a guard directly after a value definition is not supported; move it before the definition");
                    (self.prog.add(TExpr::Unit), ERROR)
                }
            },
        }
    }
}

/// Whether an interpolation's concatenation holds its `i`th part: the first always, another
/// where it is not empty.
fn kept_part(text: &str, i: usize) -> bool {
    !text.is_empty() || i == 0
}

/// Whether the span `at` lies within `span`.
fn within(at: Span, span: Span) -> bool {
    at.start >= span.start && at.end <= span.end
}

/// Whether the expression at `start` of `text` stands in braces of its own, which the parser
/// drops around a block's one expression: a `{` before it, after parentheses, blanks and
/// comments alone, and after `floor` (the enclosing block's start, whose own brace is not one).
fn braced_before(text: &str, start: u32, floor: u32) -> bool {
    let b = text.as_bytes();
    let mut i = start as usize;
    while i > floor as usize {
        let c = b[i - 1];
        if c.is_ascii_whitespace() || c == b'(' {
            i -= 1;
            continue;
        }
        // The end of a block comment: on before its start.
        if c == b'/' && i >= 2 && b[i - 2] == b'*' {
            match text[..i - 2].rfind("/*") {
                Some(open) => {
                    i = open;
                    continue;
                }
                None => return false,
            }
        }
        // The text of a line comment: on before its `//`.
        let line = text[..i].rfind('\n').map_or(0, |n| n + 1);
        if let Some(k) = line_comment(&b[line..i]) {
            i = line + k;
            continue;
        }
        return c == b'{' && i - 1 > floor as usize;
    }
    false
}

/// Where a line comment starts in the line `b`: its first `//` outside a string literal.
fn line_comment(b: &[u8]) -> Option<usize> {
    let mut quoted = false;
    let mut k = 0;
    while k < b.len() {
        match b[k] {
            b'\\' if quoted => k += 1,
            b'"' => quoted = !quoted,
            b'/' if !quoted && b.get(k + 1) == Some(&b'/') => return Some(k),
            _ => {}
        }
        k += 1;
    }
    None
}

/// The context closures of each file in the order dotty names their parameters: a closure the
/// typer made for an expected context function (its parameters `contextual$..`), a quote's hole and
/// a macro's splice (one parameter each), by their place, an enclosing closure at the same place
/// before the one it holds (`A ?=> B ?=> C`, by `depth`), copies of one closure counted once.
pub(crate) struct ContextualOrder {
    /// Per file, `(start, depth, parameters)` in order.
    pub files: FxMap<FileId, Vec<(u32, u32, u32)>>,
    /// Each closure the typer made, by its file, place and depth.
    pub closures: FxMap<TExprId, (FileId, u32, u32)>,
}

impl ContextualOrder {
    pub(crate) fn of(prog: &Program, syms: &Symbols, interner: &crate::intern::Interner, from: usize) -> ContextualOrder {
        let contextual = |e: TExprId| match prog.expr(e) {
            TExpr::Lambda(params, _) => prog.sym_list(params).first().is_some_and(|&p| interner.get(syms.sym(p).name).starts_with("contextual$")),
            _ => false,
        };
        // A closure's place: its own where the build records places, its first parameter's (the
        // closure's) otherwise.
        let place = |e: TExprId| {
            prog.span_of(e).or_else(|| match prog.expr(e) {
                TExpr::Lambda(params, _) => prog.sym_list(params).first().map(|&p| (syms.sym(p).file, syms.sym(p).span)),
                _ => None,
            })
        };
        let mut files: FxMap<FileId, Vec<(u32, u32, u32)>> = FxMap::default();
        let mut closures: FxMap<TExprId, (FileId, u32, u32)> = FxMap::default();
        // The closure a closure at its place encloses directly (its body), the depth below.
        let mut inner: FxMap<TExprId, TExprId> = FxMap::default();
        let mut enclosed: FxMap<TExprId, ()> = FxMap::default();
        for i in from..prog.exprs.len() {
            let e = TExprId(i as u32);
            if !contextual(e) {
                continue;
            }
            let TExpr::Lambda(_, body) = prog.expr(e) else { continue };
            if contextual(body) && place(body).map(|(_, s)| s.start) == place(e).map(|(_, s)| s.start) {
                inner.insert(e, body);
                enclosed.insert(body, ());
            }
        }
        for i in from..prog.exprs.len() {
            let e = TExprId(i as u32);
            if !contextual(e) || enclosed.contains_key(&e) {
                continue;
            }
            let Some((file, span)) = place(e) else { continue };
            let (mut at, mut depth) = (e, 0u32);
            loop {
                let TExpr::Lambda(params, _) = prog.expr(at) else { break };
                closures.insert(at, (file, span.start, depth));
                files.entry(file).or_default().push((span.start, depth, prog.sym_list(params).len() as u32));
                match inner.get(&at) {
                    Some(&next) => {
                        at = next;
                        depth += 1;
                    }
                    None => break,
                }
            }
        }
        let mut add = |at: Option<(FileId, crate::source::Span)>| {
            if let Some((file, span)) = at {
                files.entry(file).or_default().push((span.start, 0, 1));
            }
        };
        for q in prog.quotes.iter() {
            for &(_, code) in &q.holes {
                if code.0 as usize >= from {
                    add(prog.span_of(code));
                }
            }
        }
        for i in from..prog.exprs.len() {
            let e = TExprId(i as u32);
            if let TExpr::Splice(_) = prog.expr(e) {
                add(prog.span_of(e));
            }
        }
        for list in files.values_mut() {
            list.sort_unstable();
            list.dedup_by_key(|&mut (s, d, _)| (s, d));
        }
        ContextualOrder { files, closures }
    }

    /// The number of the first parameter of the closure at `start` and `depth` of `file`.
    pub(crate) fn number(&self, file: FileId, start: u32, depth: u32) -> Option<u32> {
        let list = self.files.get(&file)?;
        let i = list.iter().position(|&(s, d, _)| s == start && d == depth)?;
        Some(1 + list[..i].iter().map(|&(_, _, n)| n).sum::<u32>())
    }
}

/// `Desugar.makeFor.deepEquals` (Desugar.scala 2307-2311) of the generator's pattern `p` and the body `e`, each
/// `unsplice`d at every recursion: two identifiers by their names, whatever an identifier denotes (a variable, a
/// stable identifier, a backquoted name, `_`); two tuples element by element; anything else not (a bind with a body, a
/// typed pattern, a named argument, a block). A pattern's own parentheses are no node in teq's tree (`Ast::paren_pats`).
fn deep_equals(ast: &ast::Ast, p: ast::PatId, e: ExprId) -> bool {
    let Some(e) = unsplice(ast, e) else { return false };
    match (ast.pat(p), ast.expr(e)) {
        (Pat::Bind(n, None), Expr::Ident(m)) => n == m,
        (Pat::StableId(path), Expr::Ident(m)) => matches!(ast.expr(path), Expr::Ident(n) if n == m),
        (Pat::Wildcard, Expr::Ident(m)) => m == crate::names::WILDCARD,
        (Pat::Tuple(ps), Expr::Tuple(es)) => {
            let (ps, es) = (ast.pat_list(ps), ast.expr_list(es));
            ps.len() == es.len() && ps.iter().zip(es).all(|(&p, &e)| deep_equals(ast, p, e))
        }
        _ => false,
    }
}

/// `untpd.unsplice` (TreeInfo.scala 440-444) of `e`: through parentheses, a kept `Expr::Parens` and those the parser
/// collapsed alike (`Ast::written_arg`); `None` for a block, which stays one (`Ast::is_braced`: a brace block the parser
/// read as its one expression), beneath parentheses too. teq's source trees hold no `TypedSplice`.
fn unsplice(ast: &ast::Ast, e: ExprId) -> Option<ExprId> {
    let mut e = e;
    loop {
        if ast.is_braced(e) {
            return None;
        }
        match ast.expr(e) {
            Expr::Parens(inner) => e = inner,
            _ => return Some(e),
        }
    }
}

/// dotty's `GenCheckMode` (untpd.scala 185-192): what a selection on a generator does to its pattern.
#[derive(Clone, Copy, PartialEq, Eq)]
enum CheckMode {
    /// Neither filter nor check: the pattern is trivially irrefutable (packed aliases' tuple), or a guard
    /// before better fors filtered.
    Ignore,
    /// Neither filter nor check: a guard under better fors filtered before.
    Filtered,
    /// Checked to be irrefutable (from 3.4).
    Check,
    /// Checked and filtered (3.2 and 3.3).
    CheckAndFilter,
    /// Filtered where it may fail (before 3.2).
    FilterNow,
    /// Filtered always: the pattern is prefixed by `case`.
    FilterAlways,
}

impl CheckMode {
    fn of(m: ast::GenMode) -> CheckMode {
        match m {
            ast::GenMode::FilterNow => CheckMode::FilterNow,
            ast::GenMode::CheckAndFilter => CheckMode::CheckAndFilter,
            ast::GenMode::Check => CheckMode::Check,
        }
    }

    /// The mode of the `GenFrom` a guard makes (Desugar.scala 2356-2361): under better fors `FilterAlways` kept and
    /// any other `Filtered`; before them `Ignore`.
    fn after_guard(self, better: bool) -> CheckMode {
        match (better, self) {
            (true, CheckMode::FilterAlways) => CheckMode::FilterAlways,
            (true, _) => CheckMode::Filtered,
            (false, _) => CheckMode::Ignore,
        }
    }
}

/// `needsNoFilter` (Desugar.scala 2293-2297): `FilterAlways` filters always; `FilterNow` and `CheckAndFilter` but where
/// the pattern binds a variable or its syntax shows it irrefutable (`needs_no_filter`); `Check`, `Ignore` and
/// `Filtered` never.
fn needs_no_filter_in(ast: &ast::Ast, mode: CheckMode, pat: ast::PatId, rhs: ExprId) -> bool {
    match mode {
        CheckMode::FilterAlways => false,
        CheckMode::FilterNow | CheckMode::CheckAndFilter => needs_no_filter(ast, pat, rhs),
        CheckMode::Check | CheckMode::Ignore | CheckMode::Filtered => true,
    }
}

/// `makeLambda`'s parameter (Desugar.scala 2178-2198): under `FilterAlways` a case lambda of the pattern, unchecked, an
/// identifier in it a stable identifier pattern (`ForBinder::Always`); otherwise an `IdPattern` the function's
/// parameter, any other pattern a case lambda, checked (`MatchCheck.IrrefutableGenFrom`) under `Check` and
/// `CheckAndFilter` (`ForBinder::Pat`) and unchecked under the others (`ForBinder::CasePat`).
fn lambda_binder(mode: CheckMode, pat: ast::PatId) -> ForBinder {
    match mode {
        CheckMode::FilterAlways => ForBinder::Always(pat),
        CheckMode::Check | CheckMode::CheckAndFilter => ForBinder::Pat(pat),
        CheckMode::FilterNow | CheckMode::Ignore | CheckMode::Filtered => ForBinder::CasePat(pat),
    }
}

/// `TreeInfo.IdPattern` (TreeInfo.scala 517-524): an `Ident` but `_` (teq's variable `Bind` without a body, or a
/// stable or backquoted name's `StableId`), or `Typed(id: Ident, tpt)`, a typed `_` among them. A pattern in parentheses
/// of its own is a `Parens`, none (`Ast::paren_pats`), and so is a typed one whose identifier is in parentheses.
pub(super) fn is_id_pattern(ast: &ast::Ast, p: ast::PatId) -> bool {
    let ident = |p: ast::PatId| match ast.pat(p) {
        Pat::Bind(_, None) => true,
        Pat::StableId(e) => matches!(ast.expr(e), Expr::Ident(_)),
        _ => false,
    };
    if ast.is_paren_pat(p) {
        return false;
    }
    match ast.pat(p) {
        Pat::Typed(inner, _) => !ast.is_paren_pat(inner) && (ident(inner) || matches!(ast.pat(inner), Pat::Wildcard)),
        _ => ident(p),
    }
}

/// The alias pattern `p` where it is a typed variable (`x: T`, out of parentheses, no given): its name, the name's
/// span and the written type. `Desugar.makeIdPat` keeps such a pattern as it is (`Typed(id: Ident, _)` with a
/// variable that is no wildcard) and `makePatDef` makes it the plain `val x: T = e`.
pub(super) fn value_alias(ast: &ast::Ast, p: ast::PatId) -> Option<(Name, Span, TyExprId)> {
    let Pat::Typed(inner, ty) = ast.pat(p) else { return None };
    let Pat::Bind(name, None) = ast.pat(inner) else { return None };
    if !is_id_pattern(ast, p) || ast.given_binds.contains(&inner) || ast.given_binds.contains(&p) {
        return None;
    }
    Some((name, ast.pat_spans[inner.idx()], ty))
}

/// Whether an alias among the enumerators `range` has a pattern that `isNestedGivenPattern` (Desugar.scala 2338).
fn nested_given_alias(ast: &ast::Ast, range: std::ops::Range<u32>) -> bool {
    range.into_iter().any(|i| matches!(ast.enumerators[i as usize], Enumerator::Val(p, _) if is_nested_given_pattern(ast, p)))
}

/// `isNestedGivenPattern` (Desugar.scala 2206-2208) over the untyped tree: a `Bind` by its body alone, so that a
/// top-level `given T = x` (`Bind(name, Typed(_, T))` marked `Given`) nests none; any other pattern by `hasGivenBind`,
/// a bind in parentheses of its own among them (dotty's `Parens(Bind(..))`, `Ast::paren_pats`). teq's `Bind` without
/// a body is dotty's `Ident`.
fn is_nested_given_pattern(ast: &ast::Ast, p: ast::PatId) -> bool {
    match ast.pat(p) {
        Pat::Bind(_, Some(body)) if !ast.is_paren_pat(p) => has_given_bind(ast, body),
        _ => has_given_bind(ast, p),
    }
}

/// `hasGivenBind` (Desugar.scala 2200-2203): a `Bind` marked `Given` anywhere in `p`, `p` itself included
/// (`existsSubTree`), by the parser's record of those binds (`Ast::given_binds`).
fn has_given_bind(ast: &ast::Ast, p: ast::PatId) -> bool {
    if ast.given_binds.contains(&p) {
        return true;
    }
    match ast.pat(p) {
        Pat::Bind(_, Some(q)) | Pat::Typed(q, _) | Pat::NamedField(_, q) | Pat::Rest(q) => has_given_bind(ast, q),
        Pat::Ctor(_, l) | Pat::Tuple(l) | Pat::Alt(l) | Pat::Interp(_, _, l) => ast.pat_list(l).iter().any(|&q| has_given_bind(ast, q)),
        Pat::Wildcard | Pat::Bind(_, None) | Pat::Lit(_) | Pat::StableId(_) | Pat::Quote(_) | Pat::QuoteType(_) | Pat::Error => false,
    }
}

/// The bottom class `hasClassSymbol` is asked of (`Worker::has_bottom_class`).
#[derive(Clone, Copy)]
enum Bottom {
    Nothing,
    Null,
}

/// `Desugar.makeFor`'s `needsNoFilter` of a generator that filters a pattern that may fail: the
/// pattern binds a variable (`isVarBinding`: `x`, `X`, `x: T`, `_: T`, `given T`, none in parentheses), or its
/// syntax shows it irrefutable against the right side's (`isIrrefutable`: a variable, `_`, a binder of one,
/// through parentheses, a tuple of such against a tuple of as many, through parentheses, a block's result,
/// both branches of an `if`, every case of a match and a `throw`). The decision is syntactic, over the
/// parser's tree with its parentheses (`Ast::paren_pats`, dotty's `Parens`): a tuple pattern over a value of
/// a tuple type is filtered, and so is `(x: Int)`.
fn needs_no_filter(ast: &ast::Ast, pat: ast::PatId, rhs: ExprId) -> bool {
    // `isVarBinding` (Desugar.scala 2288-2291): a `Bind` marked `Given` (`given T`, `Bind(name, Typed(Ident(_), T))`)
    // is its inner pattern's, then `IdPattern` (TreeInfo.scala 518-524): an `Ident` but `_`, or `Typed(id: Ident, _)`.
    // A pattern in parentheses is a `Parens`, neither.
    fn var_binding(ast: &ast::Ast, p: ast::PatId) -> bool {
        match ast.pat(p) {
            Pat::Bind(_, Some(inner)) if !ast.is_paren_pat(p) && ast.given_binds.contains(&p) => var_binding(ast, inner),
            _ => is_id_pattern(ast, p),
        }
    }
    // `isIrrefutable` (2266-2283), its `Parens` unwrapped: teq's node is the pattern they enclose.
    fn irrefutable(ast: &ast::Ast, p: ast::PatId, rhs: ExprId) -> bool {
        match ast.pat(p) {
            Pat::Bind(_, Some(inner)) => irrefutable(ast, inner, rhs),
            Pat::Tuple(pats) => matches_tuple(ast, ast.pat_list(pats), rhs),
            // `isVarPattern` (TreeInfo.scala 205-208): a lower-case name or `_`, not backquoted.
            Pat::Bind(_, None) | Pat::Wildcard => true,
            _ => false,
        }
    }
    fn matches_tuple(ast: &ast::Ast, pats: &[ast::PatId], rhs: ExprId) -> bool {
        match ast.expr(rhs) {
            Expr::Tuple(items) => {
                let items = ast.expr_list(items);
                items.len() == pats.len() && pats.iter().zip(items).all(|(&p, &e)| irrefutable(ast, p, e))
            }
            Expr::Parens(inner) => matches_tuple(ast, pats, inner),
            Expr::Block(stmts) => match ast.stmt_list(stmts).last() {
                Some(&Stmt::Expr(last)) => matches_tuple(ast, pats, last),
                _ => false,
            },
            Expr::If(_, t, Some(e)) => matches_tuple(ast, pats, t) && matches_tuple(ast, pats, e),
            Expr::Match(_, cases) => ast.case_list(cases).iter().all(|c| matches_tuple(ast, pats, c.body)),
            Expr::Throw(_) => true,
            _ => false,
        }
    }
    var_binding(ast, pat) || irrefutable(ast, pat, rhs)
}

/// What a type mismatch's message adds after its two types: the notes, each on lines of its own (dotty's
/// `TypeMismatch.msgPostscript`, the notes it renders), then the match type's reduction note that
/// `ShowMatchTrace` adds after them (its text with its own leading blank lines).
#[derive(Clone, Debug, Default)]
pub(crate) struct MismatchNotes {
    pub notes: Vec<String>,
    pub trace: Option<String>,
}

/// A type mismatch's message, dotty's `TypeMismatch` (reporting/messages.scala at 3.8.4, `msg` and `msgPostscript`):
/// `Found:    <found>` and `Required: <required>` on lines of their own, `Found:` padded to `Required:`'s width, then
/// each note on lines of its own, then the match type's reduction note. The one renderer of the message: every site
/// that reports a type mismatch gives its types and notes to it.
pub(crate) fn mismatch_message(found: &str, required: &str, notes: &MismatchNotes) -> String {
    let mut msg = format!("Found:    {found}\nRequired: {required}");
    for note in &notes.notes {
        msg.push('\n');
        msg.push_str(note);
    }
    if let Some(trace) = &notes.trace {
        msg.push_str(trace);
    }
    msg
}
