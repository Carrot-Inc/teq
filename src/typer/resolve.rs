use super::{Env, Frame, ImportTarget, ResolvedImport, Worker, ValueImport};
use crate::ast::{self, mods, DefKind, ImportSel, ListRef, TyExpr, TyExprId};
use crate::intern::Name;
use crate::names;
use crate::source::{FileId, Span};
use crate::symbols::*;
use crate::types::*;
use std::sync::Arc;

/// A block being typed, as its deferred aliases need it (`Namer.indexExpanded`'s context per
/// statement): the depth of its frame, where its imports start, its statements and the first
/// statement the typing has not reached.
#[derive(Clone, Debug)]
pub struct LocalBlock {
    pub file: FileId,
    pub stmts: ListRef,
    pub frame_depth: usize,
    pub imports_scope: usize,
    pub next: usize,
    /// What stood where the block opened, for a block that defines a method or a given (`Worker::standing_of`).
    pub standing: Option<Box<super::context::Standing>>,
    /// The block's deferred aliases, each with its statement's place: where it is completed whichever statement
    /// names it first.
    pub alias_sites: Vec<(AliasId, usize)>,
}

/// A refinement whose members are being resolved: dotty's refinement class, whose statements
/// `Typer.typedRefinedTypeTree` indexes as a scope. A name among its type members, or one of a type
/// member its parent has, is that member of the refined type itself, `RecThis.T`
/// (`TypeAssigner.assignType` substitutes the class's `this` by the `RecThis` of the `RecType`).
#[derive(Clone, Debug)]
pub struct RefineScope {
    /// `env.frames.len()` when the scope opened: a frame above it (a member's type parameters)
    /// binds first.
    frame_depth: usize,
    /// The type members, each with its place among all the members.
    types: Vec<(Name, usize)>,
    /// The term members' symbols, made when the refinement is indexed, each with its place.
    terms: Vec<(Name, SymId, usize)>,
    /// The type members' definitions, each with its place: what a member's completer resolves.
    type_defs: Vec<(Name, ast::DefId, usize)>,
    /// The type members resolved, by their completer or in order.
    resolved: Vec<(Name, Refinement)>,
    /// The type members whose completers are running: one named again in its own info is
    /// read as abstract meanwhile, the cycle checked once the members are closed.
    completing: Vec<Name>,
    /// The place of the member being resolved: a type member at it or after it is a forward
    /// reference (`Checking.checkRefinementNonCyclic`).
    current: usize,
    parent: TypeId,
    /// The type members resolved so far, a member's written bounds while its right-hand side is
    /// resolved: what the refinement class's `this` has while its members are typed.
    infos: Vec<(Name, super::members::MemberInfo)>,
    /// Whether a member named the refined type, which may keep its binder.
    referenced: bool,
}

/// The proof, while a written type is resolved (`Worker::proving_written_type`), that it names classes and type
/// parameters alone, through structural forms only: the nodes of that tree a resolver's arm read so. A node no arm
/// approved (an alias, a selection through a path, `@uncheckedVariance`, any other form) leaves the tree unproved.
struct WrittenProof {
    file: FileId,
    span: Span,
    approved: Vec<TyExprId>,
}

thread_local! {
    static WRITTEN_PROOF: std::cell::RefCell<Option<WrittenProof>> = const { std::cell::RefCell::new(None) };
    static PROVING: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// The nodes of the written type `root` a proof has to approve, or `None` where its form is none the proof reads.
fn written_tree_nodes(ast: &crate::ast::Ast, root: TyExprId, out: &mut Vec<TyExprId>) -> bool {
    out.push(root);
    match ast.ty(root) {
        TyExpr::Name(_) | TyExpr::Select(..) => true,
        TyExpr::Apply(f, args) => written_tree_nodes(ast, f, out) && ast.ty_list(args).iter().all(|&a| written_tree_nodes(ast, a, out)),
        TyExpr::Fun(params, ret) if ast.fun_param_names(root).is_none() => ast.ty_list(params).iter().all(|&a| written_tree_nodes(ast, a, out)) && written_tree_nodes(ast, ret, out),
        TyExpr::Tuple(elems) => ast.ty_list(elems).iter().all(|&a| written_tree_nodes(ast, a, out)),
        TyExpr::Union(a, b) | TyExpr::Inter(a, b) => written_tree_nodes(ast, a, out) && written_tree_nodes(ast, b, out),
        TyExpr::ByName(t) | TyExpr::Repeated(t) => written_tree_nodes(ast, t, out),
        _ => false,
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum TypeRef {
    Class(ClassId),
    Alias(AliasId),
    Param(TParamId),
    /// An abstract type member met in the body of the class: `C.this.T`.
    Member(ClassId, Name),
    /// A type member of a stable value an import opens: `v.T` after `import v.T`.
    ValueMember(ValueImport, Name),
}

#[derive(Clone, Copy, Debug)]
pub enum TermRef {
    Local(SymId),
    This(ClassId, SymId),
    ModuleMember(ClassId, SymId),
    Global(SymId),
    Class(ClassId),
    Package(PkgId),
    /// A member of the stable val of a package or an object, imported from the val.
    ValueMember(ValueImport, SymId),
    /// A class nested in the class of such a val, imported from it and named as a term: its
    /// constructor proxy (`import o.*; Inner(1)` is `o.Inner(1)`, dotty's
    /// `NamerOps.addConstructorProxies`) or a case class's synthetic companion, a member of the
    /// val's class, read on the val.
    ValueClass(ValueImport, ClassId),
    /// The proxy of a class an object inherits from a class or trait that declares it, whose
    /// instance the object is (`import Schema.*; Record(f)` is `Schema.Record(f)`).
    ModuleClass(ClassId, ClassId),
    /// The `self =>` alias of an enclosing class: its `this`.
    SelfAlias(ClassId),
}

/// What an import's qualifier typed as an expression opens (`Worker::import_head_step`).
pub(super) enum HeadStep {
    Target(ImportTarget),
    Value((SymId, Option<ClassId>, Option<ValueImport>)),
    Stop,
}

impl TermRef {
    pub fn sym(self) -> Option<SymId> {
        match self {
            TermRef::Local(s) | TermRef::This(_, s) | TermRef::ModuleMember(_, s) | TermRef::Global(s) | TermRef::ValueMember(_, s) => {
                Some(s)
            }
            TermRef::Class(_) | TermRef::Package(_) | TermRef::SelfAlias(_) | TermRef::ValueClass(..) | TermRef::ModuleClass(..) => None,
        }
    }
}

/// An import of an extension's name (`Worker::import_alternatives`): the object it imports from,
/// where it is one, on which an extension it inherits is called, and the extensions it brings.
#[derive(PartialEq)]
pub(super) struct ImportAlternative {
    pub module: Option<ClassId>,
    pub syms: Vec<SymId>,
}

impl<'a> Worker<'a> {
    // ---- imports ----

    /// The import statements of `file` the traversal reaches before the definition `d`
    /// (`Typer.typedStats` over the package definition: the imports stay among the classes and
    /// objects in source order, the package object's members come last, `Desugar.packageDef`'s
    /// `topStats :+ grouped`): every one written before `d`, every one for a member of the package
    /// object, each checked once on this worker as `typedImport` checks it (`check_import_target`),
    /// resolved first where no lookup went through it yet.
    pub(super) fn reach_file_imports(&mut self, file: FileId, d: ast::DefId) {
        if self.ast(file).imports.is_empty() {
            return;
        }
        let limit = if super::inlining::wrapped_top_level(self.ast(file), d) { u32::MAX } else { self.ast(file).def(d).span.start };
        self.reach_file_imports_to(file, limit);
    }

    /// The import statements of `file` after its last definition, which `typedStats` reaches
    /// after it: checked with the file's last item.
    pub(super) fn reach_trailing_file_imports(&mut self, file: FileId) {
        if self.ast(file).imports.is_empty() {
            return;
        }
        self.reach_file_imports_to(file, u32::MAX);
    }

    fn reach_file_imports_to(&mut self, file: FileId, limit: u32) {
        let outer_file = std::mem::replace(&mut self.env.file, file);
        self.import_count();
        let Some(resolved) = self.file_imports[file.0 as usize].clone() else {
            self.env.file = outer_file;
            return;
        };
        let mut stmts: Vec<u32> = resolved.iter().map(|r| r.stmt).filter(|&s| s != u32::MAX && s < limit).collect();
        stmts.sort_unstable();
        stmts.dedup();
        for stmt in stmts {
            // A statement is checked once, by the first worker of a fork to reach it, every reach a
            // meeting (`claim_import`).
            if self.checked_imports.insert((file.0, stmt), ()).is_some() {
                self.meet(super::merge::Event::Import(file.0, stmt));
                continue;
            }
            if !self.claim_import(file.0, stmt) {
                continue;
            }
            let Some(target) = resolved.iter().find(|r| r.stmt == stmt).map(|r| r.target) else { continue };
            let clause = self.ast(file).imports.iter().find(|a| a.span.start == stmt).map(|a| (a.path.clone(), a.span));
            if let Some((path, span)) = clause {
                let mark = self.diags.items.len();
                self.check_import_target(target, &path, span, "import");
                if self.diags.items.len() > mark {
                    self.tell(super::merge::Event::Import(file.0, stmt));
                }
            }
        }
        self.env.file = outer_file;
    }

    /// How many imports are visible: those of the enclosing blocks and bodies, then the file's,
    /// which are resolved on first use.
    #[inline]
    pub(super) fn import_count(&mut self) -> usize {
        let file = self.env.file;
        if self.file_imports[file.0 as usize].is_none() {
            self.resolve_file_imports(file);
        }
        let all = self.file_imports[file.0 as usize].as_ref().map_or(0, |v| v.len());
        match self.env.import_limit {
            // A limit is a place in the environment's file: none for another file's list.
            Some((f, limit)) if f == file => self.env.imports.len() + self.visible_file_imports(all, limit),
            _ => self.env.imports.len() + all,
        }
    }

    /// The file imports in scope under the environment's limit (`Env::import_limit`), computed
    /// once per limit and list: how many, with their indexes kept for `import_at`.
    #[cold]
    fn visible_file_imports(&mut self, all: usize, limit: u32) -> usize {
        if let Some((over, v)) = &self.env.visible_imports {
            // Kept while the list is the one it was computed over.
            if *over == all {
                return v.len();
            }
        }
        let list = self.file_imports[self.env.file.0 as usize].clone().unwrap_or_default();
        let visible: Vec<u32> = (0..list.len() as u32).filter(|&i| list[i as usize].stmt == u32::MAX || list[i as usize].stmt < limit).collect();
        let n = visible.len();
        self.env.visible_imports = Some((all, std::sync::Arc::new(visible)));
        n
    }

    /// The visible imports from the innermost scope outwards; a scope lists its named imports
    /// before its wildcards, later ones first.
    #[inline(always)]
    pub(super) fn import_at(&self, i: usize) -> ResolvedImport {
        let local = &self.env.imports;
        match local.len().checked_sub(i + 1) {
            Some(at) => local[at],
            None => {
                let list = self.file_imports[self.env.file.0 as usize].as_ref().unwrap();
                match (&self.env.visible_imports, self.env.import_limit) {
                    (Some((_, v)), Some((f, _))) if f == self.env.file => list[v[i - local.len()] as usize],
                    _ => list[i - local.len()],
                }
            }
        }
    }

    #[inline]
    pub(super) fn import_hides(&self, imp: ResolvedImport, name: Name) -> bool {
        !imp.hidden.is_empty() && self.import_hidden.as_slice()[imp.hidden.range()].contains(&name)
    }

    /// An import sees the ones before it, so `import a.b.Models.*` can be followed by
    /// `import Kind.*`.
    #[cold]
    /// The file's top-level imports each with its clause's span, resolved as
    /// `resolve_file_imports` resolves them, for the TASTy writer, which pickles them where the
    /// source has them.
    pub fn file_import_clauses(&mut self, file: FileId) -> Vec<(Span, ResolvedImport)> {
        let clauses = &self.ast(file).imports;
        let env = Env { file, frames: Vec::new(), imports: Vec::new(), import_limit: None, visible_imports: None };
        self.once(|t| t.with_env(env, |t| clauses.iter().filter_map(|imp| t.resolve_import(imp, clauses).map(|r| (imp.span, r))).collect()))
    }

    fn resolve_file_imports(&mut self, file: FileId) {
        self.file_imports[file.0 as usize] = Some(std::sync::Arc::new(Vec::new()));
        let clauses = &self.ast(file).imports;
        let env = Env { file, frames: Vec::new(), imports: Vec::new(), import_limit: None, visible_imports: None };
        self.importing_files.push(file);
        self.once(|t| {
            t.with_env(env, |t| {
                for imp in clauses {
                    let Some(resolved) = t.resolve_import(imp, clauses) else { continue };
                    let list = std::sync::Arc::make_mut(t.file_imports[file.0 as usize].as_mut().unwrap());
                    let at = match resolved.name {
                        Some(_) => 0,
                        None => list.iter().position(|other| other.name.is_none()).unwrap_or(list.len()),
                    };
                    list.insert(at, resolved);
                }
            })
        });
        self.importing_files.pop();
    }

    /// Resolves the imports of a statement in the current environment and brings them into the
    /// scope that starts at `scope` in `Env::imports`.
    /// What it answers, in a body under the definition check, is the imports it entered, which
    /// the body's record keeps.
    #[cold]
    pub(super) fn enter_imports(&mut self, clauses: &'a [ast::Import], scope: usize) -> Vec<ResolvedImport> {
        let noting = self.checks_inline_definition() && self.quote.level == 0;
        // What a block of a captured body imports the capture keeps too (`capture_block_imports`).
        let keeping = noting || self.capturing();
        let mut entered = Vec::new();
        let mut last_checked: Option<u32> = None;
        for imp in clauses {
            // An inline expansion's imports are its definition's, recorded where it is typed.
            if self.deps.is_some() && self.inline.depth == 0 {
                self.deps_import(imp);
            }
            if let Some(local) = self.enter_value_import(imp) {
                if noting {
                    let tree = self.inline.args[&local].expr;
                    self.note_value_alias(local, tree);
                }
                continue;
            }
            if let Some(resolved) = self.resolve_import(imp, clauses) {
                if self.inline.depth > 0 {
                    let frame = self.env.frames.len() - 1;
                    self.inline.body_imports.push((frame, resolved));
                } else {
                    // The statement reached (`typedImport`): its path and its selectors checked,
                    // once per clause.
                    if last_checked != Some(imp.span.start) {
                        last_checked = Some(imp.span.start);
                        self.check_import_target(resolved.target, &imp.path, imp.span, "import");
                    }
                }
                if keeping {
                    entered.push(resolved);
                }
                self.env.push_import(scope, resolved);
            }
        }
        entered
    }

    /// `import v.{m as a}` in a block, the prefix a stable value (SLS 4.7): `a` names `v.m`,
    /// a given when `m` is one (`import init.{Underlying as Init}` over an implicit
    /// `val Underlying: Type[Underlying]`). The local stands for the selection, which each use
    /// copies. A prefix that reaches an object or a package is the ordinary import's. The
    /// local, where the import is one of these.
    #[cold]
    pub(super) fn enter_value_import(&mut self, imp: &ast::Import) -> Option<SymId> {
        let ImportSel::Name(member, alias) = imp.sel else { return None };
        if alias == Some(names::WILDCARD) {
            return None;
        }
        let Some((&head, rest)) = imp.path.split_first() else { return None };
        let Some(r) = self.lookup_term(head) else { return None };
        let Some(s) = r.sym() else { return None };
        if !matches!(self.syms.sym(s).kind, SymKind::Val | SymKind::Param | SymKind::Given) || self.syms.sym(s).by_name {
            return None;
        }
        // A given with clauses is no stable path: the ordinary import's statement check refuses
        // it (`checkLegalImportOrExportPath`), as it refuses a wildcard over it.
        if self.is_given_with_clauses(s) {
            return None;
        }
        // A local object or one nested in a class is imported from as an object is, its types
        // included.
        if self.local_module_of_sym(s).is_some() || self.inner_object_of_sym(s).is_some() {
            return None;
        }
        let stable = |t: &mut Self, ty: TypeId, n: Name| match t.find_member(ty, n) {
            Some((m, _)) => matches!(t.syms.sym(m).kind, SymKind::Val | SymKind::Given) && !t.syms.sym(m).by_name,
            None => false,
        };
        // The path's typing is an attempt: kept where the import binds, gone where it does not.
        let mark = self.attempt();
        let Some(super::apply::Callee::Value(mut te, mut ty)) = self.term_callee(r, head, imp.span) else {
            self.retract(mark);
            return None;
        };
        for &seg in rest {
            if !stable(self, ty, seg) {
                self.retract(mark);
                return None;
            }
            (te, ty) = self.apply_member(te, ty, seg, None, Vec::new(), imp.span, None);
        }
        // A method without parameters is read at each use as a value is (`import a.toInt as
        // ti`); one with parameters is not entered. A type member alone (`import m.{Key}`) is
        // the ordinary import's, which binds it as `m.Key`.
        let parameterless = |t: &mut Self, ty: TypeId, n: Name| match t.find_member(ty, n) {
            Some((m, _)) if matches!(t.syms.sym(m).kind, SymKind::Def) => {
                let sig = t.sig_of(m);
                sig.tparams.is_empty() && sig.clauses.iter().all(|c| c.params.is_empty())
            }
            _ => false,
        };
        if !stable(self, ty, member) && !parameterless(self, ty, member) {
            self.retract(mark);
            return None;
        }
        self.close(mark);
        let (m, _) = self.find_member(ty, member).unwrap();
        let given = self.syms.is_given(m);
        let (te, ty) = self.apply_member(te, ty, member, None, Vec::new(), imp.span, None);
        let name = alias.unwrap_or(member);
        let local = self.syms.new_sym(name, SymKind::Val, if given { crate::ast::mods::IMPLICIT } else { 0 }, Owner::Local, self.env.file, None, imp.span);
        let sig = self.value_sig(ty);
        let mut info = self.syms.sym_mut(local);
        info.sig = Some(sig);
        info.state().set(crate::symbols::Completion::Done);
        self.bind_inline_arg(local, te, ty);
        self.inline.import_aliases.push(local);
        self.note_import_alias(local, imp);
        self.bind_local(name, local);
        if given {
            self.bind_given(local);
        }
        Some(local)
    }

    #[cold]
    pub(super) fn class_imports(&mut self, c: ClassId) -> Arc<[(u32, ResolvedImport)]> {
        if let Some(found) = self.class_imports.get(&c) {
            return found.clone();
        }
        self.class_imports.insert(c, Arc::from(Vec::new()));
        let (file, owner, span, def) = {
            let i = self.syms.class(c);
            (i.file, i.owner, i.span, i.def)
        };
        let ast = self.ast(file);
        let body: &[ast::Stmt] = match def.map(|d| &ast.def(d).kind) {
            Some(DefKind::Class(cls)) => &cls.body,
            Some(DefKind::Given(g)) => &g.body,
            _ => &[],
        };
        let mut env = match owner {
            Owner::Local => self.anon_env(c),
            _ => self.env_at(file, owner, span.start),
        };
        env.frames.push(Frame::Class(c));
        self.dump_door("class imports", super::context::Entered::Class(c));
        // A retype forgets the imports of the file's classes, which hold their positions.
        let resolved = self.again(|t| {
            t.with_env(env, |t| {
                let scope = t.env.imports.len();
                let mut out = Vec::new();
                let outer = if t.deps.is_some() { Some(t.deps_enter_class_body(c)) } else { None };
                for stmt in body {
                    let ast::Stmt::Import(i) = *stmt else { continue };
                    let clauses = ast.import_stmt(i);
                    for imp in clauses {
                        if let Some(resolved) = t.resolve_import(imp, clauses) {
                            out.push((imp.span.start, resolved));
                            t.env.push_import(scope, resolved);
                        }
                        if t.deps.is_some() {
                            t.deps_import(imp);
                        }
                    }
                }
                if let Some(outer) = outer {
                    t.deps_leave(outer);
                }
                out
            })
        });
        let resolved: Arc<[(u32, ResolvedImport)]> = resolved.into();
        self.class_imports.insert(c, resolved.clone());
        resolved
    }

    /// The imports of a statement of the body of `c`, for the statements after it.
    #[cold]
    pub(super) fn enter_class_imports(&mut self, c: ClassId, stmt: u32, scope: usize) {
        let clauses = self.cur_ast().import_stmt(stmt);
        let (Some(first), Some(last)) = (clauses.first(), clauses.last()) else { return };
        let (from, to) = (first.span.start, last.span.start);
        let mut checked: Vec<u32> = Vec::new();
        for &(start, imp) in self.class_imports(c).iter() {
            if start >= from && start <= to {
                self.env.push_import(scope, imp);
                // The statement reached: its path checked (`typedImport`), once per clause.
                if !checked.contains(&start) {
                    checked.push(start);
                    let clause = self.cur_ast().import_stmt(stmt).iter().find(|a| a.span.start == start).map(|a| (a.path.clone(), a.span));
                    if let Some((path, span)) = clause {
                        self.check_import_target(imp.target, &path, span, "import");
                    }
                }
            }
        }
    }

    /// What the wildcard `imp` leaves out: the names its clause's other selectors take.
    fn wildcard_hidden(&mut self, imp: &ast::Import, clause: &[ast::Import]) -> ast::ListRef {
        let names: Vec<Name> = clause.iter().filter(|other| other.span.start == imp.span.start).filter_map(|other| match other.sel {
            ImportSel::Name(n, _) => Some(n),
            _ => None,
        }).collect();
        self.with_loader(|w| {
            let start = w.import_hidden.len() as u32;
            for n in &names {
                w.import_hidden.push(*n);
            }
            ast::ListRef { start, len: names.len() as u32 }
        })
    }

    /// `clause` holds the other selectors of the import, which a wildcard leaves out.
    pub(super) fn resolve_import(&mut self, imp: &ast::Import, clause: &[ast::Import]) -> Option<ResolvedImport> {
        let file = self.env.file;
        let sel = super::unused::Sel { file, span: imp.span };
        let Some(target) = self.resolve_import_path(&imp.path, imp.span) else {
            // A path of the program's that does not resolve binds nothing, and what it could
            // bind is unknown.
            if !self.program_file(file) {
                return None;
            }
            let (name, hidden) = match imp.sel {
                ImportSel::Wildcard | ImportSel::Given => (None, self.wildcard_hidden(imp, clause)),
                ImportSel::Name(_, Some(names::WILDCARD)) => return None,
                ImportSel::Name(n, alias) => (Some(alias.unwrap_or(n)), ast::ListRef::EMPTY),
            };
            return Some(ResolvedImport { name, target: ImportTarget::Unresolved, hidden, bound: None, depth: 0, stmt: imp.span.start, unimports_predef: None, sel: self.sel_ref(sel, None) });
        };
        if self.index.is_some() && !matches!(imp.sel, ImportSel::Name(names::ERROR, _)) {
            self.index_import(imp, target);
        }
        if let (true, ImportTarget::PkgAll(p)) = (self.unused.on(), target) {
            self.note_import_package(p);
        }
        let unimports_predef = self.names_predef(&imp.path, target).then_some(imp.span.start);
        let (name, member) = match imp.sel {
            ImportSel::Wildcard | ImportSel::Given => {
                // A `given` selector brings the givens that conform to its clause's bound
                // (`ImportInfo.givenBound`), and the names of its type use their imports. Each
                // type is typed with the import (`Namer.importBound`: `typedAheadType(sel.bound)`),
                // what fails reported and an `ErrorType` in the union (`given_bounds`).
                let (own, bound) = match imp.sel {
                    ImportSel::Given => self.given_bounds(imp, clause),
                    _ => (None, None),
                };
                let hidden = self.wildcard_hidden(imp, clause);
                let given_only = matches!(imp.sel, ImportSel::Given);
                let target = match target {
                    ImportTarget::PkgAll(p) if given_only => ImportTarget::PkgGivens(p),
                    ImportTarget::ClassAll(c) if given_only => ImportTarget::ClassGivens(c),
                    ImportTarget::ValueAll(v) if given_only => ImportTarget::ValueGivens(v),
                    t => t,
                };
                return Some(ResolvedImport { name: None, target, hidden, bound, depth: 0, stmt: imp.span.start, unimports_predef, sel: self.sel_ref(sel, own) });
            }
            // `import Predef.{x as _}` binds nothing but still takes the root import away.
            ImportSel::Name(_, Some(names::WILDCARD)) if unimports_predef.is_some() => {
                return Some(ResolvedImport { name: None, target: ImportTarget::UnimportPredef, hidden: ast::ListRef::EMPTY, bound: None, depth: 0, stmt: imp.span.start, unimports_predef, sel: self.sel_ref(sel, None) });
            }
            ImportSel::Name(n, alias) => {
                self.check_selector_order(imp, clause, n);
                // An unimport (`x as _`) binds nothing (`ImportInfo.forwardMapping` has no entry
                // for it): an import of no name, kept so that the statement is reached and its
                // selectors checked (`check_import_selectors_at`).
                if alias == Some(names::WILDCARD) {
                    let target = match target {
                        ImportTarget::PkgAll(p) => ImportTarget::PkgMember(p, names::ERROR),
                        ImportTarget::ClassAll(c) => ImportTarget::ClassMember(c, names::ERROR),
                        ImportTarget::ValueAll(v) => ImportTarget::ValueMember(v, names::ERROR),
                        _ => return None,
                    };
                    return Some(ResolvedImport { name: Some(names::ERROR), target, hidden: ast::ListRef::EMPTY, bound: None, depth: 0, stmt: imp.span.start, unimports_predef, sel: super::unused::SelRef::NONE });
                }
                (alias.unwrap_or(n), n)
            }
        };
        // A name a clause with a wildcard renames is among the wildcard's exclusions, which
        // `ImportInfo.importedImplicits` checks first: it brings no implicit under either name.
        let renamed_beside_wildcard = name != member
            && clause.iter().any(|other| other.span.start == imp.span.start && matches!(other.sel, ImportSel::Wildcard | ImportSel::Given));
        let bound = renamed_beside_wildcard.then_some(NOTHING);
        let target = match target {
            ImportTarget::PkgAll(p) => ImportTarget::PkgMember(p, member),
            ImportTarget::ClassAll(c) => ImportTarget::ClassMember(c, member),
            ImportTarget::ValueAll(v) => ImportTarget::ValueMember(v, member),
            t => t,
        };
        Some(ResolvedImport { name: Some(name), target, hidden: ast::ListRef::EMPTY, bound, depth: 0, stmt: imp.span.start, unimports_predef, sel: self.sel_ref(sel, None) })
    }

    /// Whether the import's qualifier is `Predef`, one of scalac's root imports: the std's
    /// package `scala` standing for it, or scala-library's object.
    fn names_predef(&self, path: &[Name], target: ImportTarget) -> bool {
        let scala = |n: &Name| self.interner.get(*n) == "scala";
        let root = match path {
            [names::PREDEF] => true,
            [s, names::PREDEF] => scala(s),
            [r, s, names::PREDEF] => *r == names::ROOT && scala(s),
            _ => false,
        };
        root && match target {
            ImportTarget::PkgAll(p) => p == self.b.scala_pkg,
            ImportTarget::ClassAll(c) => self.loaded.as_ref().and_then(|l| l.predef) == Some(c),
            _ => false,
        }
    }

    /// Whether an import in scope takes `Predef`'s root import away, as scalac's `unimported`. A
    /// file's import reaches the classes that start after it.
    #[cold]
    pub(super) fn predef_unimported(&mut self) -> bool {
        let n_local = self.env.imports.len();
        let outermost = self.env.frames.iter().find_map(|f| match f {
            Frame::Class(c) | Frame::Ctor(c) if self.syms.class(*c).file == self.env.file => Some(self.syms.class(*c).span.start),
            _ => None,
        });
        (0..self.import_count()).any(|i| match self.import_at(i).unimports_predef {
            Some(at) => i < n_local || outermost.map_or(true, |start| start > at),
            None => false,
        })
    }

    /// The selectors before `imp` on the same import line: a wildcard has to be the last of them
    /// (`Parsers.importSelector`'s `idOK`).
    #[cold]
    fn check_selector_order(&mut self, imp: &ast::Import, clause: &[ast::Import], _n: Name) {
        let mut earlier = clause.iter().filter(|other| other.span.start == imp.span.start);
        for other in earlier.by_ref() {
            if std::ptr::eq(other, imp) {
                break;
            }
            if matches!(other.sel, ImportSel::Wildcard | ImportSel::Given) {
                self.error_by(crate::source::Group::Parser, imp.span, "named imports cannot follow wildcard imports".to_string());
                return;
            }
        }
    }

    /// `Checking.checkImportSelectors` of the import statement at `span`, run where
    /// `typedImport` runs it, the statement reached (`check_import_target`): each named selector
    /// of the clause against the qualifier `target` resolved to, whose members are complete by then.
    pub(super) fn check_import_selectors_at(&mut self, target: ImportTarget, span: Span) {
        let base = match target {
            ImportTarget::PkgMember(p, _) | ImportTarget::PkgAll(p) | ImportTarget::PkgGivens(p) => ImportTarget::PkgAll(p),
            ImportTarget::ClassMember(c, _) | ImportTarget::ClassAll(c) | ImportTarget::ClassGivens(c) => ImportTarget::ClassAll(c),
            ImportTarget::ValueMember(v, _) | ImportTarget::ValueAll(v) | ImportTarget::ValueGivens(v) => ImportTarget::ValueAll(v),
            _ => return,
        };
        let file = self.env.file;
        let ast = self.ast(file);
        let clause: Vec<ast::Import> = ast.imports.iter().chain(ast.local_imports.iter()).filter(|i| i.span.start == span.start).cloned().collect();
        for i in 0..clause.len() {
            if let ImportSel::Name(n, alias) = clause[i].sel {
                self.check_import_selector(&clause[i], &clause, base, n, alias);
            }
        }
    }

    /// `Checking.checkImportSelectors` for the named selector `n` (renamed `alias`, `_` an
    /// unimport) of `imp`: the name is a member of the qualifier (`NotAMember`, at the name), an
    /// unimport of a name an earlier selector imported is "unimported and imported", or twice
    /// (`UnimportedAndImported`), and a name an earlier selector's target already takes is
    /// imported twice (`ImportedTwice`, at the rename). The error name of a malformed clause is
    /// no selector (`sel.name != nme.ERROR`).
    #[cold]
    fn check_import_selector(&mut self, imp: &ast::Import, clause: &[ast::Import], target: ImportTarget, n: Name, alias: Option<Name>) {
        if n == names::ERROR {
            return;
        }
        let file = self.env.file;
        let sel = imp.selector_span;
        let name_len = self.name_str(n).len() as u32;
        let name_span = Span::new(sel.start, (sel.start + name_len).min(sel.end.max(sel.start)));
        if let Some(msg) = self.import_member_missing(imp, target, n) {
            self.diags.error(file, name_span, msg);
        }
        let unimport = alias == Some(names::WILDCARD);
        let rename = alias.filter(|&a| a != names::WILDCARD).unwrap_or(n);
        let mut originals: Vec<Name> = Vec::new();
        let mut targets: Vec<Name> = Vec::new();
        for other in clause.iter().filter(|other| other.span.start == imp.span.start) {
            if std::ptr::eq(other, imp) {
                break;
            }
            if let ImportSel::Name(m, r) = other.sel {
                originals.push(m);
                if r != Some(names::WILDCARD) {
                    targets.push(r.unwrap_or(m));
                }
            }
        }
        if unimport {
            if originals.contains(&n) {
                let other = if targets.contains(&n) { "and imported" } else { "twice" };
                let msg = format!("{} is unimported {} on the same import line.", self.name_str(n), other);
                self.diags.error(file, name_span, msg);
            }
        } else if targets.contains(&rename) {
            let at = match alias {
                Some(r) => {
                    let len = self.name_str(r).len() as u32;
                    Span::new(sel.end.saturating_sub(len).max(sel.start), sel.end)
                }
                None => name_span,
            };
            let msg = format!("{} is imported twice on the same import line.", self.name_str(rename));
            self.diags.error(file, at, msg);
        }
    }

    /// `NotAMember` for an import's named selector: the message where `member` is no member of
    /// the qualifier `target` (`qualType.member(name)`, the term or the type), which is what no
    /// lookup through the selector could bind: a term, a type or an extension method (teq keeps
    /// extensions apart from the members), each by the lookup the import itself makes
    /// (`Binding::via_import`, `import_extensions`). A package's members are its entries, a
    /// package object's and its exports'. A qualifier typed as an expression whose type is not its
    /// symbol's (a transparent method's expansion that is no path, a method's eta-expansion) is
    /// checked against no type: another worker reading the import knows the symbol alone.
    fn import_member_missing(&mut self, imp: &ast::Import, target: ImportTarget, member: Name) -> Option<String> {
        let program = self.program_file(self.env.file);
        // The members every value has, which no class declares here (`Any`'s and `AnyRef`'s, found
        // through a type's bases by `qualType.member`; a package has none).
        let universal = matches!(
            self.name_str(member).as_str(),
            "==" | "!=" | "##" | "asInstanceOf" | "isInstanceOf" | "equals" | "hashCode" | "toString" | "getClass" | "eq" | "ne" | "synchronized" | "notify" | "notifyAll" | "wait" | "clone" | "finalize"
        );
        let (probe_target, shown) = match target {
            ImportTarget::PkgAll(p) => (ImportTarget::PkgMember(p, member), None),
            ImportTarget::ClassAll(_) | ImportTarget::ValueAll(_) if universal => return None,
            ImportTarget::ClassAll(c) if program => {
                let ty = self.types.class(c, &[]);
                (ImportTarget::ClassMember(c, member), Some(self.show(ty)))
            }
            // A qualifier typed as an expression (a method's call, a transparent method's
            // expansion) is checked by the tree's type (`qualType.member(name)`), the method's
            // declared result here: `value noSuchMember is not a member of C` for an `import
            // p.noSuchMember` over a `def p: C`.
            ImportTarget::ValueAll(v) if program => {
                let ty = self.import_value_ret(v);
                let ty = self.zonk(ty);
                if ty == ERROR || self.types.contains_error(ty) || matches!(self.types.get(ty), Type::Var(_)) {
                    return None;
                }
                // Only a class's own type has members this lookup knows all of; anything else is
                // taken as the import was before, its names read where they are used: an opaque
                // type's members are its underlying type's, and a type parameter's, an
                // intersection's or a refinement's go through bounds and parts. A builtin type's
                // members are the typer's primitives (`n.toLong`, `n + 1`) and the std's extensions
                // that stand for scala-library's members (`builtin_member_exists`).
                let shape = self.deref_alias(ty);
                let Type::Class(c, _) = self.types.get(shape) else { return None };
                if self.syms.class(c).kind == ClassKind::Opaque {
                    return None;
                }
                if self.syms.class(c).kind == ClassKind::Builtin || self.is_builtin_type(shape) {
                    if self.builtin_member_exists(shape, member) {
                        return None;
                    }
                    let shown = self.widen_lit(ty);
                    return Some(format!("value {} is not a member of {}", self.name_str(member), self.show(shown)));
                }
                if self.has_member_or_std_extension(ty, member) || self.value_export_term(ty, member).is_some() {
                    return None;
                }
                let shown = self.widen_lit(ty);
                (ImportTarget::ValueMember(v, member), Some(self.show(shown)))
            }
            _ => return None,
        };
        let probe = ResolvedImport {
            name: Some(member),
            target: probe_target,
            hidden: ast::ListRef::EMPTY,
            bound: None,
            depth: 0,
            stmt: imp.span.start,
            unimports_predef: None,
            sel: super::unused::SelRef::NONE,
        };
        if <TermRef as Binding>::via_import(self, probe, member).is_some() || <TypeRef as Binding>::via_import(self, probe, member).is_some() {
            return None;
        }
        let mut extensions = Vec::new();
        self.import_extensions(probe, member, &mut extensions);
        if !extensions.is_empty() {
            return None;
        }
        match (target, shown) {
            (ImportTarget::PkgAll(p), _) => {
                let pkg = self.syms.pkg(p);
                let exports = pkg.has_exports();
                let known = self.syms.entry_named(self.interner, p, member).is_some()
                    || (self.demand_std(p, member, crate::stdindex::TYPE | crate::stdindex::TERM) && self.syms.entry_named(self.interner, p, member).is_some())
                    || ((self.loaded.is_some() || self.syms.pkg(p).package_object.is_some() || exports) && {
                        // An export table still being built may hold the member.
                        let blocks = self.export_blocks;
                        self.pkg_exports_of(p).map_or(false, |e| e.extensions.contains_key(&member)) || self.export_blocks != blocks
                    });
                (!known).then(|| format!("{} is not a member of the package", self.name_str(member)))
            }
            (_, Some(shown)) => Some(format!("value {} is not a member of {}", self.name_str(member), shown)),
            _ => None,
        }
    }

    /// Whether the builtin type `t` has the member `name` as scala-library's class has it
    /// (`qualType.member(name)` there): `Any`'s members; a number's conversions
    /// (`prims::NUMERIC_CONVERSIONS`), its arithmetic, comparison, and for an integral one its
    /// bitwise and shift operators (`prims::classify`), and its unary `-`, `+` and `~`; a
    /// boolean's `!`, `&`, `|`, `^`, `&&` and `||`; and what the std's extensions stand for
    /// (`builtin_member_like`: the JDK's `String` methods, `Array`'s members).
    fn builtin_member_exists(&mut self, t: TypeId, name: Name) -> bool {
        let text = self.name_ref(name).to_string();
        if matches!(text.as_str(), "==" | "!=" | "##" | "asInstanceOf" | "isInstanceOf" | "equals" | "hashCode" | "toString" | "getClass" | "eq" | "ne") {
            return true;
        }
        if let Some(rank) = self.is_numeric(t) {
            if super::prims::NUMERIC_CONVERSIONS.contains(&text.as_str()) {
                return true;
            }
            let integral = rank <= super::prims::R_LONG;
            match super::prims::classify(name) {
                Some(super::prims::OpClass::Arith | super::prims::OpClass::Compare) => return true,
                Some(super::prims::OpClass::Bits | super::prims::OpClass::Shift) if integral => return true,
                _ => {}
            }
            if text == "unary_-" || text == "unary_+" || (integral && text == "unary_~") {
                return true;
            }
        }
        if t == self.b.t_boolean && matches!(text.as_str(), "unary_!" | "&" | "|" | "^" | "&&" | "||") {
            return true;
        }
        self.builtin_member_like(t, name)
    }

    /// Whether the given a name resolves to through the `given` selector `imp` conforms to the
    /// bound of what its clause brings (`Typer.selection`'s `checkBounds`): a test of the import
    /// on a name's lookup, the bound's check apart.
    #[inline]
    fn import_admits_ref(&mut self, imp: ResolvedImport, r: TermRef) -> bool {
        imp.bound.is_none() || self.import_bound_admits(imp, r)
    }

    #[cold]
    #[inline(never)]
    fn import_bound_admits(&mut self, imp: ResolvedImport, r: TermRef) -> bool {
        match (imp.bound, r.sym()) {
            (Some(bound), Some(s)) => {
                let given = self.imported_given(imp, (s, super::implicits::GivenScope::Lexical));
                self.matches_import_bound(given, bound)
            }
            _ => true,
        }
    }

    /// The type of the `given T` selector `imp`, resolved with what it reports, and the bound of
    /// the givens its clause `clause` brings (`Namer.importBound`): the union of its `given`
    /// selectors' types from the left, none where it is `Any` (a selector without a type makes
    /// it so) or an erroneous type, to which every given conforms (an `ErrorType` is a
    /// `FlexType`).
    fn given_bounds(&mut self, imp: &ast::Import, clause: &[ast::Import]) -> (Option<TypeId>, Option<TypeId>) {
        let own = imp.bound.map(|b| self.resolve_type(b));
        let file = self.env.file;
        let mut bound = NOTHING;
        for other in clause.iter().filter(|o| o.span.start == imp.span.start && matches!(o.sel, ImportSel::Given)) {
            let t = if other.span == imp.span {
                own
            } else {
                // Another selector's type, whose report at it is its own; what resolving it does
                // elsewhere on the way (the file's imports resolved first) keeps its diagnostics.
                other.bound.map(|b| {
                    let mark = self.diags.items.len();
                    let t = self.resolve_type(b);
                    let at = other.selector_span;
                    let elsewhere: Vec<crate::source::Diagnostic> = self.diags.items.drain(mark..).filter(|d| !(d.file == file && d.span.start >= at.start && d.span.end <= at.end)).collect();
                    self.diags.extend(elsewhere);
                    t
                })
            };
            // `bound | t`, `TypeComparer.lub`: an `ErrorType`, a subtype and a supertype of every
            // type, is dropped after a type, which it conforms to, and drops every type after it
            // (`dropIfSub`), so that `{given Int, given Missing}` brings the `Int`s alone and
            // `{given Missing, given Int}` every given.
            bound = match t {
                None => ANY,
                Some(t) if bound == NOTHING => t,
                Some(t) if t == ERROR || self.canon(bound) == ANY || bound == ERROR => bound,
                Some(t) => self.types.union(bound, t),
            };
            if self.canon(bound) == ANY || bound == ERROR {
                break;
            }
        }
        let own = own.filter(|&t| t != ERROR);
        (own, (self.canon(bound) != ANY && bound != ERROR).then_some(bound))
    }

    /// The first segment is a name in scope where the import stands, earlier imports included.
    /// A segment may also be a value whose type is a class (`import quotes.reflect.*`, where
    /// `quotes` is a given `Quotes`): the members are then selected on that type, and an object
    /// among them is what the import opens.
    fn resolve_import_path(&mut self, path: &[Name], span: Span) -> Option<ImportTarget> {
        self.resolve_qualifier(path, span, false)
    }

    /// The qualifier of an import or an export clause, typed as a path where the clause stands
    /// (dotty's `typedImportQualifier`, `Namer.exportForwarders`: `typedAheadExpr` in the clause's
    /// context): packages and objects, then a stable value and the stable vals and objects selected
    /// on it (`env.api.Nested`), a value reached as an import's `ValueAll`. `export` words the
    /// errors as an export's and takes an object's own val read in its body as a value.
    pub(super) fn resolve_qualifier(&mut self, path: &[Name], span: Span, export: bool) -> Option<ImportTarget> {
        let word = if export { "export" } else { "import" };
        let mut target: Option<ImportTarget> = None;
        let mut value: Option<TypeId> = None;
        // The stable val of a package or an object the path has reached, whose type is read
        // only when a further segment selects on it: the import may be resolved while that
        // type is being named.
        let mut static_val: Option<(SymId, Option<ClassId>, Option<ValueImport>)> = None;
        for &seg in path {
            if let Some(reached) = static_val.take() {
                let ty = self.import_entry_ret(reached);
                value = Some(self.zonk(ty));
                // A member of the value may be one of its class's export forwarders.
                self.complete_forwarders_of_type(ty);
                // An object nested in a class, or a stable val, selected on the stable value: the
                // import reads its members through that value (`import o.R.*`, `import o.R.S.*`,
                // `import env.api.*`), which becomes an entry of its own.
                if let Some((m, _)) = self.find_member(ty, seg) {
                    if (self.inner_object_of_sym(m).is_some() || self.is_stable_path_member(m)) && self.is_accessible(m) {
                        let prev = self.push_import_value(reached);
                        static_val = Some((m, None, Some(prev)));
                        value = None;
                        continue;
                    }
                }
            }
            let next = match (target, value) {
                (_, Some(ty)) => self.import_step_value(ty, seg),
                // An export's head that is the module val of an object nested in a class or a
                // block is a value, the path the forwarders read (`Foo.this.MyEnum`), as dotty
                // types the qualifier as an expression; an import opens the object.
                (None, _) if export && self.module_val_head(seg).is_some() => {
                    static_val = self.module_val_head(seg);
                    continue;
                }
                (None, _) => match self.import_head(seg) {
                    Some(t) => Some(Ok(t)),
                    None => {
                        let head = self.lookup_term(seg);
                        if let Some(TermRef::This(c, s)) = head {
                            if self.illegal_instance_prefix(c, s, span, word) {
                                return None;
                            }
                        }
                        // The import's qualifier reads the value it names (`transformAllDeep(imp.expr)`).
                        if let Some(s) = head.and_then(|r| r.sym()) {
                            self.use_sym(s, span);
                        }
                        static_val = head.and_then(|r| self.static_import_val(r));
                        if static_val.is_some() {
                            continue;
                        }
                        // A term that is no stable value: the qualifier typed as an expression
                        // (`typedImportQualifier`'s `typedExpr(expr, AnySelectionProto)`), a
                        // transparent method's its expansion, the members its type's; checked
                        // at the statement (`check_import_target`).
                        match head.and_then(|r| r.sym().map(|s| (r, s))) {
                            Some((r, s)) if self.import_checked_term(s) => {
                                // The path before the member: its object, or the enclosing
                                // instance it is read on (`Test.q`, `Use.this.d`).
                                let prefix: Vec<super::import_check::PathStep> = match r {
                                    TermRef::ModuleMember(c, _) => vec![super::import_check::PathStep::Object(c)],
                                    TermRef::This(c, _) if self.syms.class(c).kind == ClassKind::Object => vec![super::import_check::PathStep::Object(c)],
                                    TermRef::This(c, _) => vec![super::import_check::PathStep::This(c)],
                                    _ => Vec::new(),
                                };
                                match self.import_head_step(r, s, &prefix, seg, span, export) {
                                    HeadStep::Target(t) => Some(Ok(t)),
                                    HeadStep::Value(v) => {
                                        static_val = Some(v);
                                        continue;
                                    }
                                    HeadStep::Stop => return None,
                                }
                            }
                            _ => self.import_value_head(seg).map(Err),
                        }
                    }
                },
                (Some(ImportTarget::PkgAll(p)), _) => match self.import_step_pkg(p, seg) {
                    Some(t) => Some(Ok(t)),
                    None => {
                        static_val = self.pkg_term(p, seg).and_then(|r| self.static_import_val(r));
                        if static_val.is_some() {
                            continue;
                        }
                        None
                    }
                },
                (Some(ImportTarget::ClassAll(c)), _) => match self.import_step_class(c, seg) {
                    Some(t) => Some(Ok(t)),
                    None => {
                        static_val = self.module_term(c, seg).and_then(|r| self.static_import_val(r));
                        if static_val.is_some() {
                            continue;
                        }
                        // An object's member that is no stable value (`A.bad`): the qualifier
                        // typed as an expression, checked at the statement (`import_head_step`).
                        if self.syms.class(c).kind == ClassKind::Object {
                            if let Some((r, m)) = self.module_term(c, seg).and_then(|r| r.sym().map(|m| (r, m))).filter(|&(_, m)| self.import_checked_term(m)) {
                                match self.import_head_step(r, m, &[super::import_check::PathStep::Object(c)], seg, span, export) {
                                    HeadStep::Target(t) => Some(Ok(t)),
                                    HeadStep::Value(v) => {
                                        static_val = Some(v);
                                        continue;
                                    }
                                    HeadStep::Stop => return None,
                                }
                            } else {
                                None
                            }
                        } else {
                            None
                        }
                    }
                },
                _ => None,
            };
            match next {
                Some(Ok(t)) => {
                    target = Some(t);
                    value = None;
                }
                Some(Err(ty)) => value = Some(ty),
                None => {
                    // The error name a malformed clause's qualifier is (`Ident(nme.ERROR)`):
                    // resolved to nothing without a report, as `typedIdent` types it.
                    if seg == names::ERROR {
                        return None;
                    }
                    if let (None, Some(TermRef::Local(s))) = (target, self.lookup_term(seg)) {
                        if self.syms.sym(s).kind == SymKind::Var {
                            let ty = self.sig_of(s).ret;
                            let msg = format!("({} : {}) is not a valid {} prefix, since it is not an immutable path", self.name_str(seg), self.show(ty), word);
                            self.error(span, msg);
                            return None;
                        }
                    }
                    let is_value = match target {
                        None => self.lookup_term(seg).is_some(),
                        Some(ImportTarget::PkgAll(p)) => self.pkg_term(p, seg).is_some(),
                        Some(ImportTarget::ClassAll(c)) => self.module_term(c, seg).is_some(),
                        _ => false,
                    };
                    let problem = if is_value { "is not an object or a package" } else { "not found" };
                    let msg = format!("cannot resolve {}: {} {}", word, self.name_str(seg), problem);
                    // A head found nowhere may be a name an unresolved import in scope would bind
                    // (`import demo.implicits._; import demo._`): an error type through that import,
                    // without a report of its own.
                    if target.is_none() && !is_value {
                        self.not_found_error(seg, span, msg, None);
                    } else {
                        self.error(span, msg);
                    }
                    return None;
                }
            }
        }
        if let Some(value) = static_val {
            // The value path checked as dotty checks the typed path (`checkLegalImportOrExportPath`):
            // a lazy val's realizability among it.
            let id = self.push_import_value(value);
            return Some(ImportTarget::ValueAll(id));
        }
        if let Some(ty) = value {
            if let [seg] = path {
                if self.lookup_term(*seg).and_then(|r| r.sym()).map_or(false, |s| self.is_given_with_clauses(s)) {
                    let msg = format!("{} is not a valid {} prefix, since it is not an immutable path", self.show(ty), word);
                    self.error(span, msg);
                    return None;
                }
            }
            let msg = format!("cannot resolve {}: {} is not an object or a package", word, self.name_str(*path.last().unwrap()));
            self.error(span, msg);
            return None;
        }
        target.or(Some(ImportTarget::PkgAll(ROOT_PKG)))
    }

    /// The typed path of an import's value (`static_import_val`'s chain): each value selected on
    /// the one before it, the first on its object or enclosing instance.
    pub(super) fn import_value_steps(&self, value: (SymId, Option<ClassId>, Option<ValueImport>)) -> Vec<super::import_check::PathStep> {
        let mut out = Vec::new();
        let mut at = Some(value);
        while let Some((s, module, prev)) = at {
            out.push(super::import_check::PathStep::Term(s));
            match prev {
                Some(v) => at = Some(self.import_values[v.0 as usize]),
                None => {
                    // The member's object, or the enclosing instance it is read on (`Use.this.d`).
                    if let Some(c) = module {
                        out.push(if self.syms.class(c).kind == ClassKind::Object { super::import_check::PathStep::Object(c) } else { super::import_check::PathStep::This(c) });
                    }
                    at = None;
                }
            }
        }
        out.reverse();
        out
    }

    /// A term an import's path reaches that the importer does not take as a stable value: a
    /// method, a given with clauses, a var, whose path `checkLegalImportOrExportPath` checks
    /// (`import_check`).
    fn import_checked_term(&mut self, s: SymId) -> bool {
        match self.syms.sym(s).kind {
            SymKind::Def => !self.is_stable_forwarder(s),
            SymKind::Var => true,
            SymKind::Given => self.is_given_with_clauses(s),
            _ => false,
        }
    }

    /// The qualifier `r`, the term `s` that is no stable path, typed as an expression
    /// (`Typer.typedImportQualifier`: `typedExpr(imp.expr, AnySelectionProto)`), as dotty's
    /// `Namer.importSym` types it ahead for a lookup through the import: a parameterless method's
    /// call, one applied to its givens, a transparent method's expansion (`Typer.adapt`'s
    /// `Inlines.inlineCall`), an error reported. What the import opens is the typed tree's
    /// type: an object, a stable path's value, or the members of the type. The tree is kept for
    /// the checks at the statement (`check_import_target`); a bare reference's are the
    /// `TermRef`'s (`prefix` then `Term(s)`).
    fn import_head_step(&mut self, r: TermRef, s: SymId, prefix: &[super::import_check::PathStep], seg: Name, span: Span, export: bool) -> HeadStep {
        use super::import_check::{ImportHead, PathStep};
        let Some(callee) = self.term_callee(r, seg, span) else { return HeadStep::Stop };
        let mark = self.failure_mark();
        // An import's qualifier is typed with the import symbol as owner, and an implicit search
        // under it starts at the first enclosing context whose scope or owner differs
        // (`Implicits.inferImplicit`, i12802): the givens of the block the import stands in are
        // not candidates, an enclosing block's and a method's parameters are. An export's path is
        // the class completer's (`exportForwarders`), under no such rule.
        let block_givens = match (export, self.env.frames.last_mut()) {
            (false, Some(Frame::Locals { givens, .. })) => Some(std::mem::take(givens)),
            _ => None,
        };
        let (te, ty) = self.apply_callee(callee, None, Vec::new(), span, None);
        if let (Some(saved), Some(Frame::Locals { givens, .. })) = (block_givens, self.env.frames.last_mut()) {
            *givens = saved;
        }
        let ty = self.zonk(ty);
        // A transparent inline method's tree is its expansion (`Typer.adapt`'s `Inlines.inlineCall`),
        // whose type the checks read (`C is not a valid import prefix` for a `transparent inline def
        // p: C = new C`), never the method's `TermRef`.
        let transparent = self.syms.sym(s).mods & (mods::TRANSPARENT | mods::INLINE) == (mods::TRANSPARENT | mods::INLINE);
        let bare = !transparent
            && match self.prog.expr(te) {
                crate::tir::TExpr::Static(x) | crate::tir::TExpr::Local(x) | crate::tir::TExpr::Field(_, x) => x == s,
                crate::tir::TExpr::CallStatic(x, l) | crate::tir::TExpr::CallMethod(_, x, l) => x == s && l.len == 0,
                _ => false,
            };
        // A qualifier whose typing failed resolves nothing more (`errorTree`).
        if self.failed_since(mark) || self.types.contains_error(ty) {
            return HeadStep::Stop;
        }
        // Kept for the checks at the statement (`check_import_target`): a bare reference as the
        // `TermRef` it is (its stability its info's, its purity the reference's), any other tree
        // by its type and purity.
        let (steps, shown) = if bare {
            let mut steps = prefix.to_vec();
            steps.push(PathStep::Term(s));
            let shown = steps.iter().map(|&st| self.step_shown(st)).collect::<Vec<_>>().join(".");
            (steps, shown)
        } else {
            (Vec::new(), String::new())
        };
        self.import_heads.insert((self.env.file.0, span.start), ImportHead { te, ty, steps, shown });
        let module = match r {
            TermRef::ModuleMember(c, _) | TermRef::This(c, _) => Some(c),
            _ => None,
        };
        match self.types.get(ty) {
            Type::Class(c, args) if self.types.items(args).is_empty() && self.syms.class(c).kind == ClassKind::Object => HeadStep::Target(ImportTarget::ClassAll(c)),
            Type::Term(t) if matches!(self.syms.sym(t).kind, SymKind::Object(_)) => match self.syms.sym(t).kind {
                SymKind::Object(c) => HeadStep::Target(ImportTarget::ClassAll(c)),
                _ => unreachable!(),
            },
            Type::Term(_) | Type::Select(..) => match self.value_import_of_path(ty) {
                Some(v) => HeadStep::Value(v),
                // The members of the path's type, read on the qualifier (`import_entry_ret`).
                None => HeadStep::Value((s, module, None)),
            },
            // The members of the expression's type, the import's value the qualifier itself
            // (dotty's `ImportInfo` over the typed expression), its legality checked at the
            // statement.
            _ => HeadStep::Value((s, module, None)),
        }
    }

    /// The stable path `ty` as the value an import opens (`static_import_val`'s chain): each
    /// member on the value before it.
    fn value_import_of_path(&mut self, ty: TypeId) -> Option<(SymId, Option<ClassId>, Option<ValueImport>)> {
        match self.types.get(ty) {
            Type::Term(s) => {
                let r = match self.syms.sym(s).owner {
                    Owner::Local => TermRef::Local(s),
                    Owner::Package(_) => TermRef::Global(s),
                    Owner::Class(c) if self.syms.class(c).kind == ClassKind::Object => TermRef::ModuleMember(c, s),
                    Owner::Class(c) => TermRef::This(c, s),
                };
                self.static_import_val(r)
            }
            Type::Select(p, s) => {
                let prev = self.value_import_of_path(p)?;
                if !self.is_stable_path_member(s) {
                    return None;
                }
                let v = self.push_import_value(prev);
                Some((s, None, Some(v)))
            }
            _ => None,
        }
    }

    /// A val of a package or an object, a local val or parameter, or a val of an enclosing
    /// class's instance, that an import may select members of: a stable path, as scalac requires
    /// of an import's qualifier (`Checking.checkStable`), read on that instance (`C.this.v`).
    fn static_import_val(&mut self, r: TermRef) -> Option<(SymId, Option<ClassId>, Option<ValueImport>)> {
        let (s, module) = match r {
            TermRef::Global(s) => (s, None),
            TermRef::ModuleMember(c, s) => (s, Some(c)),
            // A val of an enclosing class's instance or of an enclosing object, read on it
            // (`page.this.ui`), as dotty types the qualifier.
            TermRef::This(c, s) => (s, Some(c)),
            TermRef::Local(s) if matches!(self.syms.sym(s).kind, SymKind::Val | SymKind::Param | SymKind::Given) => (s, None),
            // A stable member of an imported value: the path goes on through that value.
            TermRef::ValueMember(v, s) => return self.is_stable_path_member(s).then_some((s, None, Some(v))),
            _ => return None,
        };
        let info = self.syms.sym(s);
        // An enum's singleton case is a stable val of the enum's type (`DesugarEnums`' `val A: E`).
        let stable = matches!(info.kind, SymKind::Val | SymKind::Param | SymKind::Given | SymKind::EnumValue(_)) && !info.by_name && info.mods & ast::mods::MUTABLE == 0;
        let stable = stable || self.is_stable_forwarder(s);
        (stable && !self.is_given_with_clauses(s)).then_some((s, module, None))
    }

    /// A member of an enclosing class's instance that no import may select on, reported: a var or
    /// a method, which is no stable path (E083), and a lazy val that is not final, which is no
    /// legal one (`Checking.checkLegalImportOrExportPath`, its realizability). The member's type
    /// is shown where reading it types no initialiser in the middle of a completion, which may
    /// be the completion of a class that initialiser makes.
    fn illegal_instance_prefix(&mut self, c: ClassId, s: SymId, span: Span, word: &str) -> bool {
        let info = self.syms.sym(s);
        let (kind, mods) = (info.kind, info.mods);
        let known = info.sig.is_some() || self.completing == 0 || self.declares_type(s);
        // With the member's type at hand the qualifier is typed as an expression
        // (`typedImportQualifier`), a transparent inline method's as its expansion, and the
        // statement checks the typed tree (`import_head_step`, `check_import_target`): its
        // stability, its realizability, and the selectors against its type (`value noSuchMember
        // is not a member of C`).
        if known {
            return false;
        }
        let parameterless = kind == SymKind::Def && (!known || self.sig_of(s).clauses.is_empty()) && !self.is_stable_forwarder(s);
        let final_member = mods & (mods::FINAL | mods::PRIVATE) != 0 || self.syms.class(c).kind == ClassKind::Object || self.syms.class(c).mods & mods::FINAL != 0;
        let lazy = kind == SymKind::Val && mods & mods::LAZY != 0 && !final_member;
        if kind != SymKind::Var && !parameterless && !lazy {
            return false;
        }
        let shown = match known {
            true => {
                let ty = self.sig_of(s).ret;
                format!(" : {}{}", if parameterless { "=> " } else { "" }, self.show(ty))
            }
            false => String::new(),
        };
        let path = format!("({}.this.{}{})", self.name_str(self.syms.class(c).name), self.name_str(self.syms.sym(s).name), shown);
        let msg = match lazy {
            true => format!("{} is not a legal path since it refers to nonfinal lazy value {}", path, self.name_str(self.syms.sym(s).name)),
            false => format!("{} is not a valid {} prefix, since it is not an immutable path", path, word),
        };
        self.error(span, msg);
        true
    }

    /// The value an export's head names where it is the module val of an object nested in a
    /// class or a block (not an object's symbol of its own), read as the static vals are.
    fn module_val_head(&mut self, seg: Name) -> Option<(SymId, Option<ClassId>, Option<ValueImport>)> {
        let r = self.lookup_term(seg)?;
        let s = r.sym()?;
        if matches!(self.syms.sym(s).kind, SymKind::Object(_)) || (self.local_module_of_sym(s).is_none() && self.inner_object_of_sym(s).is_none()) {
            return None;
        }
        self.static_import_val(r)
    }

    /// A member a path may go on through (dotty's `isStableMember`): a val that is no var, a
    /// field of a constructor's parameter that is not by name, a given without parameters, an
    /// enum's simple case, a stable export's forwarder.
    pub(super) fn is_stable_path_member(&mut self, m: SymId) -> bool {
        let info = self.syms.sym(m);
        match info.kind {
            SymKind::Val | SymKind::Param => !info.by_name && info.mods & ast::mods::MUTABLE == 0,
            SymKind::Given => !self.is_given_with_clauses(m),
            SymKind::Def => self.is_stable_forwarder(m),
            // An enum's simple case, a stable val of its companion (dotty's `Enum` case value).
            SymKind::EnumValue(_) => true,
            _ => false,
        }
    }

    /// Whether `s` is an export's forwarder of a stable public member, its path referring to no
    /// private value: dotty gives such a forwarder `StableRealizable` and the type
    /// `path.member.type` (`Namer.exportForwarders`: `isStableMember && isPublic &&
    /// pathType.isStable && !refersToPrivate(pathType)`), so that it is a path itself (`export
    /// metadata.tournamentId` then `export tournamentId.isDefined`). Every value path a forwarder
    /// reads is stable.
    pub(super) fn is_stable_forwarder(&mut self, s: SymId) -> bool {
        // A forwarder made stable, or a library's def its pickle marks so.
        if self.syms.sym(s).stable {
            return true;
        }
        let Some(fwd) = self.syms.forward_of(s) else { return false };
        let target = fwd.target;
        if self.syms.sym(target).mods & (ast::mods::PRIVATE | ast::mods::PROTECTED) != 0 || !self.is_stable_path_member(target) {
            return false;
        }
        // A package's member has no path to read (`Forward::STATIC`).
        let mut v = (!fwd.is_static()).then_some(ValueImport(fwd.path));
        while let Some(at) = v {
            let (val, _, prev) = self.import_values[at.0 as usize];
            if self.syms.sym(val).mods & ast::mods::PRIVATE != 0 {
                return false;
            }
            v = prev;
        }
        true
    }

    /// Whether the definition of `s` writes its type (a val's or a method's result).
    fn declares_type(&self, s: SymId) -> bool {
        let info = self.syms.sym(s);
        match info.def {
            Some(d) => match &self.ast(info.file).def(d).kind {
                ast::DefKind::Val { ty, .. } => ty.is_some(),
                ast::DefKind::Fun(f) => f.ret.is_some(),
                _ => false,
            },
            None => info.sig.is_some(),
        }
    }

    /// A given that takes type or term parameters, a method rather than a path (dotty's
    /// `Parsers.givenDef`).
    pub(super) fn is_given_with_clauses(&mut self, s: SymId) -> bool {
        self.syms.sym(s).kind == SymKind::Given && self.is_method_sym(s)
    }

    /// A value in scope whose type is a class: the type its members are selected on.
    fn import_value_head(&mut self, seg: Name) -> Option<TypeId> {
        let s = self.lookup_term(seg)?.sym()?;
        let info = self.syms.sym(s);
        if !matches!(info.kind, SymKind::Val | SymKind::Param | SymKind::Def | SymKind::Given) {
            return None;
        }
        // Imports are resolved before the bodies of the file are typed: only a declared type
        // can be read here.
        let declared = match info.def {
            Some(d) => match &self.ast(info.file).def(d).kind {
                ast::DefKind::Val { ty, .. } => ty.is_some(),
                ast::DefKind::Fun(f) => f.ret.is_some(),
                ast::DefKind::Given(_) => true,
                _ => false,
            },
            None => info.sig.is_some(),
        };
        if !declared {
            return None;
        }
        let ret = self.sig_of(s).ret;
        let ret = self.zonk(ret);
        // `quotes.reflect` of a `def quotes(using q: Quotes): q.type`: the members of `Quotes`.
        let ret = if self.types.is_path(ret) { self.widen_path(ret) } else { ret };
        matches!(self.types.get(ret), Type::Class(..)).then_some(ret)
    }

    /// The member `seg` of a value's type: an object opens the import, a value carries on.
    fn import_step_value(&mut self, ty: TypeId, seg: Name) -> Option<Result<ImportTarget, TypeId>> {
        self.complete_forwarders_of_type(ty);
        let (sym, _) = self.find_member(ty, seg)?;
        let member_ty = self.sig_of(sym).ret;
        let member_ty = self.zonk(member_ty);
        match self.types.get(member_ty) {
            Type::Class(c, _) if self.syms.class(c).kind == ClassKind::Object => Some(Ok(ImportTarget::ClassAll(c))),
            Type::Class(..) => Some(Err(member_ty)),
            _ => None,
        }
    }

    fn import_head(&mut self, seg: Name) -> Option<ImportTarget> {
        match self.lookup_term(seg)? {
            TermRef::Package(p) => Some(ImportTarget::PkgAll(p)),
            r => {
                let s = r.sym()?;
                match self.syms.sym(s).kind {
                    SymKind::Object(c) => Some(ImportTarget::ClassAll(c)),
                    // A block's local object is a value of its module class (the import qualifier is
                    // the local module's term), imported from as a local class's instance is: its
                    // members, its parents' among them, read through the value, not a static module.
                    _ if self.local_module_of_sym(s).is_some() => None,
                    _ => self.inner_object_of_sym(s).map(ImportTarget::ClassAll),
                }
            }
        }
    }

    pub(super) fn import_step_pkg(&mut self, p: PkgId, seg: Name) -> Option<ImportTarget> {
        if let Some(sub) = self.demand_pkg(p, seg) {
            return Some(ImportTarget::PkgAll(sub));
        }
        match self.pkg_term(p, seg)? {
            // A JDK package entered by the lookup (`import java.time.*` as the first JDK path).
            TermRef::Package(sub) => Some(ImportTarget::PkgAll(sub)),
            r => match self.syms.sym(r.sym()?).kind {
                SymKind::Object(c) => Some(ImportTarget::ClassAll(c)),
                _ => None,
            },
        }
    }

    pub(super) fn import_step_class(&mut self, c: ClassId, seg: Name) -> Option<ImportTarget> {
        let m = self.module_term(c, seg)?.sym()?;
        match self.syms.sym(m).kind {
            SymKind::Object(oc) => Some(ImportTarget::ClassAll(oc)),
            _ => None,
        }
    }

    // ---- name lookup ----

    /// The packages of the file's `package` clauses, innermost first, and `scala`, computed once
    /// per file. A clause `a.b.c` does not open `a.b` and `a`; the empty package is only visible
    /// to files without a clause.
    pub(super) fn pkg_chain(&mut self) -> Arc<[PkgId]> {
        let file = self.env.file.0 as usize;
        if let Some(chain) = self.file_chains.get(file).and_then(|c| c.as_ref()) {
            return chain.clone();
        }
        let ast = self.cur_ast();
        let mut out = Vec::with_capacity(4);
        let mut p = ROOT_PKG;
        let mut seg = 0;
        for &end in &ast.package_clauses {
            while seg < end as usize {
                p = self.syms.scoped(self.interner, p, ast.package[seg]).and_then(|e| e.pkg).expect("the namer created the package");
                seg += 1;
            }
            out.push(p);
        }
        out.reverse();
        if out.is_empty() {
            out.push(ROOT_PKG);
        }
        if !out.contains(&self.b.scala_pkg) {
            out.push(self.b.scala_pkg);
        }
        // `java.lang` is imported behind `scala`, as scalac's root imports order them.
        if let Some(lang) = self.java_lang_pkg() {
            if !out.contains(&lang) {
                out.push(lang);
            }
        }
        let chain: Arc<[PkgId]> = out.into();
        // A pseudo file another worker appended has no slot here yet.
        if self.file_chains.len() <= file {
            self.file_chains.resize(file + 1, None);
        }
        self.file_chains[file] = Some(chain.clone());
        chain
    }

    pub(crate) fn class_scope_type(&mut self, c: ClassId, name: Name) -> Option<TypeRef> {
        let info = self.syms.class(c);
        if let Some(&p) = info.tparams.iter().find(|&&p| self.syms.tparam(p).name == name) {
            return Some(TypeRef::Param(p));
        }
        if let Some(&n) = info.nested.get(&name) {
            return Some(TypeRef::Class(n));
        }
        if let Some(&a) = info.type_aliases.get(&name) {
            return Some(self.alias_ref(c, a));
        }
        if info.inherits_types {
            if let Some(r) = self.inherited_type_member(c, name) {
                return Some(r);
            }
        }
        let info = self.syms.class(c);
        if info.kind == ClassKind::Enum {
            if let Some(&n) = info.companion.and_then(|co| self.syms.class(co).info.nested.get(&name)) {
                return Some(TypeRef::Class(n));
            }
        }
        // A type member of the self type is in scope through `c.this`, whose underlying type is
        // the class's self type (`findRef` on `thisType`, `ClassInfo.selfType`): an abstract type
        // or alias of a class of the self type, path-dependent, or a class nested in one.
        if let Some(r) = self.self_type_type_member(c, name) {
            return Some(r);
        }
        if let Some(r) = self.exports_of(c).and_then(|e| e.types.get(&name).copied()) {
            return Some(r);
        }
        // So is a type a class of the self type exports (lila's `FormHelper`, `self: I18nHelper
        // & AssetHelper =>`, naming the `Translate` that `I18nHelper` exports), a member of the
        // self type as dotty's `findRef` finds it through `this`.
        self.self_type_export(c, |e| e.types.get(&name).copied())
    }

    /// The type member `name` of a class of `c`'s self type, as `c.this` reaches it: an alias or
    /// abstract type of the class or its bases through `c.this` (`TypeRef::Member`), a class
    /// nested in it as its subclasses inherit it (`inherited_type_member`'s shapes).
    fn self_type_type_member(&mut self, c: ClassId, name: Name) -> Option<TypeRef> {
        let declared = self.syms.class(c).declared_self?;
        let mut parts = vec![declared];
        while let Some(t) = parts.pop() {
            let t = self.deref_alias(t);
            match self.types.get(t) {
                Type::Inter(a, b) => parts.extend([a, b]),
                Type::Class(k, _) if k != c => {
                    self.complete_class(k);
                    if self.syms.class(k).base_types.iter().any(|&(b, _)| self.syms.class(b).type_aliases.contains_key(&name)) {
                        return Some(TypeRef::Member(c, name));
                    }
                    let object = self.syms.class(k).kind == ClassKind::Object;
                    if let Some(&n) = self.syms.class(k).nested.get(&name) {
                        return Some(if !object && self.is_inner_class(n) { TypeRef::Member(c, name) } else { TypeRef::Class(n) });
                    }
                    if let Some(r) = self.inherited_type_member(k, name) {
                        return Some(match r {
                            TypeRef::Member(_, n) => TypeRef::Member(c, n),
                            other => other,
                        });
                    }
                }
                _ => {}
            }
        }
        None
    }

    /// What `pick` takes of the export table of a class of `c`'s self type, the first that has it.
    #[inline]
    pub(super) fn self_type_export<T>(&mut self, c: ClassId, pick: impl Fn(&super::exports::ExportScope) -> Option<T>) -> Option<T> {
        // Most classes declare no self type: nothing to look through, decided before any work.
        let declared = self.syms.class(c).declared_self?;
        self.self_type_export_rest(c, declared, pick)
    }

    #[cold]
    #[inline(never)]
    fn self_type_export_rest<T>(&mut self, c: ClassId, declared: TypeId, pick: impl Fn(&super::exports::ExportScope) -> Option<T>) -> Option<T> {
        let mut parts: Vec<TypeId> = vec![declared];
        while let Some(t) = parts.pop() {
            match self.types.get(t) {
                Type::Class(k, _) if k != c => {
                    if let Some(found) = self.exports_of(k).and_then(|e| pick(&e)) {
                        return Some(found);
                    }
                }
                Type::Inter(a, b) => parts.extend([a, b]),
                _ => {}
            }
        }
        None
    }

    /// Whether `c` or one of its base types declares the type member `name`.
    pub(super) fn has_type_member(&mut self, c: ClassId, name: Name) -> bool {
        self.complete_class(c);
        self.syms.class(c).base_types.iter().any(|&(b, _)| self.syms.class(b).type_aliases.contains_key(&name))
    }

    /// How the alias `a` of class `c` is named inside `c`: an abstract member through `this`.
    /// Whether a wildcard import's type member is one the import selects where it is read:
    /// dotty's import `selection` keeps the members `accessibleFrom` the reference, a private one
    /// only inside its owner or the owner's companion.
    fn wildcard_type_accessible(&self, r: TypeRef) -> bool {
        match r {
            TypeRef::Class(n) => self.is_class_accessible(n),
            TypeRef::Alias(a) if self.private_alias(a) => {
                let Owner::Class(owner) = self.syms.aliases[a.idx()].owner else { return true };
                let companion = self.syms.class(owner).companion;
                self.env.frames.iter().any(|f| matches!(f, Frame::Class(k) | Frame::Ctor(k) if *k == owner || Some(*k) == companion))
            }
            _ => true,
        }
    }

    /// Whether a wildcard import's term member is one the import selects where it is read: a
    /// private one only inside its owner or the owner's companion (`wildcard_type_accessible`).
    fn wildcard_term_accessible(&self, r: TermRef) -> bool {
        r.sym().map_or(true, |s| self.syms.sym(s).mods & crate::ast::mods::PRIVATE == 0 || self.is_accessible(s))
    }

    fn alias_ref(&self, c: ClassId, a: AliasId) -> TypeRef {
        let info = &self.syms.aliases[a.idx()];
        if info.is_abstract() {
            TypeRef::Member(c, info.name)
        } else {
            TypeRef::Alias(a)
        }
    }

    /// A type member an ancestor of `c` declares, as seen inside `c`: through `c.this` where
    /// the ancestor's parameters take the arguments `c` extends it with (`type Typeclass[T] =
    /// TypeClass[T]` of `Common[TypeClass[_]]`, inside a `Derivation[TC[_]] extends
    /// Common[TC]`), by the alias itself where nothing is to substitute.
    fn inherited_type_member(&mut self, c: ClassId, name: Name) -> Option<TypeRef> {
        self.inherited_named.current();
        // Kept once the class was completed for it.
        if let Some(&(at, found)) = self.inherited_named.types.get(&(c, name)) {
            if !crate::symbols::type_member_written_since(name, at) {
                return found;
            }
        }
        self.inherited_type_member_found(c, name)
    }

    /// `inherited_type_member` where nothing is kept for the name yet.
    #[inline(never)]
    fn inherited_type_member_found(&mut self, c: ClassId, name: Name) -> Option<TypeRef> {
        self.complete_class(c);
        let stamp = crate::symbols::type_member_stamp();
        // A name no base declares is no member, without a search (dotty's `memberNames`).
        let found = if self.bases_declare(c, name) { self.inherited_type_member_uncached(c, name) } else { None };
        self.inherited_named.types.insert((c, name), (stamp, found));
        found
    }

    fn inherited_type_member_uncached(&mut self, c: ClassId, name: Name) -> Option<TypeRef> {
        let object = self.syms.class(c).kind == ClassKind::Object;
        // A Java class's static member class is no entry of the class: it is a member of the
        // class's companion (`enter_java_class`), so `Double` inside a class below
        // `java.awt.geom.Point2D` is no `Point2D.Double`.
        for i in 1..self.syms.class(c).base_types.len() {
            let b = self.syms.class(c).base_types[i].0;
            // An opaque type of a trait is the object's own copy through an object.
            if let Some(&n) = self.syms.class(b).nested.get(&name).filter(|&&n| object && self.is_opaque_path_class(n)) {
                return Some(TypeRef::Class(self.derived_opaque(n, c)));
            }
            // A class nested in a class or trait is inherited with it (`new C` in a subclass),
            // through the subclass's `this` (`Sub.this.C`, an object's own type for an object).
            if let Some(&n) = self.syms.class(b).nested.get(&name).filter(|_| self.syms.class(b).kind != ClassKind::Object) {
                if self.is_inner_class(n) {
                    return Some(TypeRef::Member(c, name));
                }
                return Some(TypeRef::Class(n));
            }
            if let Some(&a) = self.syms.class(b).type_aliases.get(&name) {
                // Through the subclass's `this`, as dotty's `TypeRef(Bar.this, Bla)` sees its info
                // from the prefix: what the alias names of its owner's `this` is the subclass's
                // (`type Bla[X <: A] = X` of `Foo` in `Bar extends Foo` has the bound `Bar.this.A`).
                let through_this = !self.syms.class(b).tparams.is_empty() || (b != c && self.syms.class(b).kind != ClassKind::Object);
                return Some(match self.alias_ref(b, a) {
                    TypeRef::Member(_, n) => TypeRef::Member(c, n),
                    TypeRef::Alias(_) if through_this => TypeRef::Member(c, name),
                    other => other,
                });
            }
        }
        None
    }

    /// An object read from a jar enters its members when it completes. One another worker is
    /// completing is waited for (`complete_class`), not read half entered; one this thread is
    /// completing is read as far as it is.
    #[inline]
    fn complete_loaded_module(&mut self, c: ClassId) {
        let info = self.syms.class(c);
        if info.state() != Completion::Done && info.def.is_none() && self.loaded.is_some() {
            self.complete_class(c);
        }
    }

    /// Whether completing the program's class `c` would complete a class whose completion is
    /// under way, its parents read off the syntax (`parent_class`) as far as they are not
    /// complete.
    fn completion_reaches_in_progress(&mut self, c: ClassId, seen: &mut Vec<ClassId>) -> bool {
        // A lookup of a parent's name that meets an import of an object asks again: answered as
        // reaching one, the object left as it is.
        thread_local! { static CHECKING: std::cell::Cell<bool> = const { std::cell::Cell::new(false) }; }
        if seen.is_empty() {
            if CHECKING.with(|c| c.replace(true)) {
                return true;
            }
            seen.push(c);
            let reaches = self.completion_reaches_in_progress_of(c, seen);
            CHECKING.with(|c| c.set(false));
            return reaches;
        }
        if seen.contains(&c) {
            return false;
        }
        seen.push(c);
        self.completion_reaches_in_progress_of(c, seen)
    }

    fn completion_reaches_in_progress_of(&mut self, c: ClassId, seen: &mut Vec<ClassId>) -> bool {
        let info = self.syms.class(c);
        match info.state().get() {
            Completion::Done => false,
            Completion::Suspended => unreachable!("only a signature suspends"),
            // Under way on this worker; another worker's completion is waited for and done.
            Completion::InProgress => !self.forked || info.state().mine(),
            Completion::NotStarted => {
                let (file, owner, span) = (info.file, info.owner, info.span);
                let Some(def) = info.def else { return false };
                let parent_tys: Vec<TyExprId> = match &self.ast(file).def(def).kind {
                    DefKind::Class(cls) => cls.parents.iter().map(|p| p.ty).collect(),
                    DefKind::Given(g) => vec![g.ty],
                    _ => Vec::new(),
                };
                if parent_tys.is_empty() {
                    return false;
                }
                let env = self.env_at(file, owner, span.start);
                let parents: Vec<ClassId> = self.with_env(env, |t| parent_tys.iter().filter_map(|&ty| t.parent_class(ty)).collect());
                parents.into_iter().any(|p| self.completion_reaches_in_progress(p, seen))
            }
        }
    }

    /// A type that is nested in the object `c` or exported by it.
    pub fn module_type(&mut self, c: ClassId, name: Name) -> Option<TypeRef> {
        self.complete_loaded_module(c);
        if let Some(&n) = self.syms.class(c).nested.get(&name) {
            return Some(TypeRef::Class(n));
        }
        if let Some(&a) = self.syms.class(c).type_aliases.get(&name) {
            return Some(self.alias_ref(c, a));
        }
        // What the object inherits is known once it is complete: a class header importing it
        // may be completed first (`import Dsl.*` above `object Dsl extends DslBase`). Not where
        // the completion would reach the class whose header is being completed (`import O.*`
        // above `class Y extends Z`, `O` extending a subclass of `Y`): dotty's lookup reads that
        // class's members as far as they are entered, which the object's own are.
        if self.syms.class(c).state() == Completion::NotStarted && !self.completion_reaches_in_progress(c, &mut Vec::new()) {
            self.complete_class(c);
            // Its export clauses' type forwarders, made at its completion, are its own members.
            if let Some(&a) = self.syms.class(c).type_aliases.get(&name) {
                return Some(self.alias_ref(c, a));
            }
        }
        if self.syms.class(c).inherits_types {
            if let Some(r) = self.inherited_type_member(c, name) {
                return Some(r);
            }
        }
        // A std object standing for a JDK class takes the class's nested classes it leaves out
        // (`AbstractMap.SimpleEntry` on the JVM) when one is asked for.
        if self.loaded.is_some() && self.syms.class(c).def.is_some() && self.java_member_miss(c) {
            if let Some(&n) = self.syms.class(c).nested.get(&name) {
                return Some(TypeRef::Class(n));
            }
        }
        self.exports_of(c)?.types.get(&name).copied()
    }

    pub fn lookup_type(&mut self, name: Name) -> Option<TypeRef> {
        self.lookup::<TypeRef>(name, None)
    }

    pub fn lookup_type_at(&mut self, name: Name, span: Span) -> Option<TypeRef> {
        self.lookup::<TypeRef>(name, Some(span))
    }

    /// The type named `name` of package `p`: its entries' (the package objects' members as their
    /// selection admits them, `select_pkg_member`), what the selection reports given.
    #[inline]
    pub fn pkg_type(&mut self, p: PkgId, name: Name) -> Option<TypeRef> {
        let found = self.pkg_type_entered(p, name);
        self.note_pkg_selection(p, name, true);
        found
    }

    #[inline]
    fn pkg_type_entered(&mut self, p: PkgId, name: Name) -> Option<TypeRef> {
        self.complete_package_forwarders(p, name);
        let (class, alias) = self.syms.type_named(self.interner, p, name);
        if let Some(found) = class.map(TypeRef::Class).or(alias.map(TypeRef::Alias)) {
            return self.visible_pkg_type(p, found);
        }
        if self.syms.pkg(p).has_exports() {
            if let Some(&r) = self.pkg_exports_of(p).as_ref().and_then(|e| e.types.get(&name)) {
                return Some(r);
            }
        }
        if p == self.b.scala_pkg {
            if let Some(c) = self.arity_class_named(name) {
                return Some(TypeRef::Class(c));
            }
        }
        // The std file defining the name enters first; then the jars and the JDK are asked.
        if self.demand_std(p, name, crate::stdindex::TYPE) {
            let (class, alias) = self.syms.type_named(self.interner, p, name);
            if let Some(found) = class.map(TypeRef::Class).or(alias.map(TypeRef::Alias)) {
                return self.visible_pkg_type(p, found);
            }
            if let Some(&r) = self.pkg_exports_of(p).as_ref().and_then(|e| e.types.get(&name)) {
                return Some(r);
            }
        }
        if self.may_bind_std(name) && self.sees_std_bindings_alone(p) {
            if let Some(bound) = self.std_bound_type(p, name) {
                return Some(bound);
            }
        }
        if self.sees_classpath() || self.std_bridges_into(p) {
            if let Some(bound) = self.std_bound_type(p, name) {
                return Some(bound);
            }
            // With several workers, what another worker entered since the entries were read above.
            if self.load_pkg_member(p, name) || self.forked {
                // An object of the jar names no type: the package object's alias of the same name
                // (`zio.Trace`) is the type.
                let (class, alias) = self.syms.type_named(self.interner, p, name);
                let loaded = class.map(TypeRef::Class).or(alias.map(TypeRef::Alias));
                if loaded.is_some() {
                    return loaded;
                }
            }
            // Another module's top-level exports, its package objects entered now.
            if self.syms.pkg(p).has_exports() {
                if let Some(&r) = self.pkg_exports_of(p).as_ref().and_then(|e| e.types.get(&name)) {
                    return Some(r);
                }
            }
        }
        let obj = self.syms.pkg(p).package_object?;
        let found = self.module_type(obj, name)?;
        self.visible_pkg_type(p, found)
    }

    /// The Java packages the std's platform layer bridges into without defining them: a std
    /// file names `java.time.ZoneId` (`TimeZone.toZoneId`), which is the JDK's on the JVM and a
    /// jar's on JavaScript, so those names come from the classpath as a program's would.
    fn std_bridges_into(&self, p: PkgId) -> bool {
        if self.loaded.is_none() || !self.source(self.env.file).is_std {
            return false;
        }
        let mut at = Some(p);
        while let Some(k) = at.filter(|&k| k != ROOT_PKG) {
            let parent = self.syms.pkg(k).parent;
            if self.interner.get(self.syms.pkg(k).name) == "time" && parent.map_or(false, |j| self.interner.get(self.syms.pkg(j).name) == "java" && self.syms.pkg(j).parent == Some(ROOT_PKG)) {
                return true;
            }
            at = parent;
        }
        false
    }

    /// A jar's `private[p]` alias is not seen from outside `p`.
    fn visible_pkg_type(&self, p: PkgId, found: TypeRef) -> Option<TypeRef> {
        if let TypeRef::Alias(a) = found {
            if self.loaded.as_ref().map_or(false, |l| l.qualified_private_aliases.contains_key(&a)) && !self.file_within_pkg(p) {
                return None;
            }
        }
        Some(found)
    }

    /// Whether the current file's package is `p` or one under it.
    fn file_within_pkg(&self, p: PkgId) -> bool {
        let mut pkg = Some(self.file_pkgs[self.env.file.0 as usize]);
        while let Some(k) = pkg {
            if k == p {
                return true;
            }
            pkg = self.syms.pkg(k).parent;
        }
        false
    }

    /// The standard library is written against itself alone; a program's files and the jars
    /// see the classpath, and so does the library signature this worker maps.
    #[inline]
    pub(super) fn sees_classpath(&self) -> bool {
        let Some(loaded) = &self.loaded else { return false };
        let file = self.env.file;
        loaded.scala_library || self.mapping_signature || !self.source(file).is_std || loaded.is_jar(file)
    }

    /// A program's file without a class path, whose library names (`scala.collection.Seq`) are the
    /// std's by `STD_BINDINGS` as a class path's would be, for a package under `scala` or `java`, where
    /// every package the bindings map from is (a program's own package, the most asked, is none).
    #[inline]
    fn sees_std_bindings_alone(&self, p: PkgId) -> bool {
        let mut top = p;
        while let Some(parent) = self.syms.pkg(top).parent.filter(|&q| q != ROOT_PKG) {
            top = parent;
        }
        let root = self.syms.pkg(top).name;
        (root == crate::names::SCALA || root == crate::names::JAVA) && self.loaded.is_none() && !self.source(self.env.file).is_std
    }

    /// `sees_classpath` for a worker that does not hold the loader's lock, which a library
    /// signature is mapped under alone: what the lock's holder maps is not this worker's.
    pub(super) fn sees_classpath_outside_lock(&self) -> bool {
        let Some(loaded) = &self.loaded else { return false };
        let file = self.env.file;
        loaded.scala_library || !self.source(file).is_std || loaded.is_jar(file)
    }

    #[inline]
    /// A term of a package: a member of its package object, which the loader spills into the
    /// package, is read through the object.
    fn package_term(&self, s: SymId) -> TermRef {
        // A reference resolves a deprecated member of a package here: the std's, whose reading
        // left the checks off (`Syntax::std`), turns them on before the reference is checked; one
        // the std makes itself (its `val Stream = immutable.Stream`, typed for its inferred
        // type) checks nothing, the std's code giving no warnings.
        if self.syms.sym(s).mods & crate::ast::mods::DEPRECATED != 0 && !self.source(self.env.file).is_std {
            super::deprecation::note_deprecated();
        }
        match self.syms.sym(s).owner {
            Owner::Class(c) => TermRef::ModuleMember(c, s),
            _ => TermRef::Global(s),
        }
    }

    /// A lone extension method of the package is a term of it where it is called with the
    /// receiver as its first argument (`strip("hello")`, a library body's `Predef.nn[T](x)`);
    /// a bare reference finds it through its receiver, so that it takes no name from a
    /// companion's synthesized members and clashes with no import.
    pub fn pkg_term(&mut self, p: PkgId, name: Name) -> Option<TermRef> {
        let found = self.pkg_term_entered(p, name);
        self.note_pkg_selection(p, name, false);
        found
    }

    /// `pkg_term` of the package's entries, the package objects' members as their selection
    /// admits them (`select_pkg_member`).
    fn pkg_term_entered(&mut self, p: PkgId, name: Name) -> Option<TermRef> {
        self.complete_package_forwarders(p, name);
        let lone_extension = self.extension_call_head || self.in_jar(self.env.file);
        // The entry's alias, an export's type forwarder of a class standing for the class's
        // companion where nothing else of the name is a term.
        let mut alias = None;
        let defined = self.syms.entry_named(self.interner, p, name).and_then(|e| {
            let lone_extension = match e.extensions.as_slice() {
                [s] if lone_extension => Some(self.package_term(*s)),
                _ => None,
            };
            alias = e.alias;
            e.term
                .map(|s| self.package_term(s))
                .or(e.class.filter(|&c| !self.skip_proxy(c)).map(TermRef::Class))
                .or(e.pkg.map(TermRef::Package))
                .or(lone_extension)
        });
        let defined = match (defined, alias) {
            (None, Some(a)) if self.syms.aliases[a.idx()].exported => self.exported_alias_pkg_term(p, name, a),
            (found, _) => found,
        };
        if let Some(found) = defined {
            // A builtin class whose companion a std file holds (`Array`) enters it; one whose
            // companion the jars hold is looked up there once; a Java class a signature named
            // (`DayOfWeek` from `getDayOfWeek`) is read for its statics when a term names it
            // (`DayOfWeek.MONDAY`).
            if matches!(found, TermRef::Class(c) if self.syms.class(c).kind == ClassKind::Builtin) && self.demand_std(p, name, crate::stdindex::TERM) {
                if let Some(s) = self.syms.entry_named(self.interner, p, name).and_then(|e| e.term) {
                    return Some(self.package_term(s));
                }
            }
            let placeholder = matches!(found, TermRef::Class(c) if self.is_java_placeholder(c));
            if self.sees_classpath() && (placeholder || matches!(found, TermRef::Class(c) if self.syms.class(c).kind == ClassKind::Builtin)) {
                // With several workers the entries read above may be older than the loader's:
                // another worker may have entered the name since, which the loader then has
                // nothing to enter for, and the entries are read again.
                if self.load_pkg_member(p, name) || self.forked {
                    if let Some(s) = self.syms.entry_named(self.interner, p, name).and_then(|e| e.term) {
                        return Some(if placeholder { self.package_term(s) } else { TermRef::Global(s) });
                    }
                }
            }
            return Some(found);
        }
        if self.syms.pkg(p).has_exports() {
            if let Some(&r) = self.pkg_exports_of(p).as_ref().and_then(|e| e.terms.get(&name)) {
                self.ref_exported = true;
                return Some(r);
            }
        }
        if p == self.b.scala_pkg {
            if let Some(c) = self.arity_class_named(name) {
                return Some(TermRef::Class(c));
            }
        }
        if self.demand_std(p, name, crate::stdindex::TERM) {
            let found = self.syms.entry_named(self.interner, p, name).and_then(|e| {
                let lone_extension = match e.extensions.as_slice() {
                    [s] if lone_extension => Some(self.package_term(*s)),
                    _ => None,
                };
                e.term.map(|s| self.package_term(s)).or(e.class.map(TermRef::Class)).or(e.pkg.map(TermRef::Package)).or(lone_extension)
            });
            if found.is_some() {
                return found;
            }
            if let Some(&r) = self.pkg_exports_of(p).as_ref().and_then(|e| e.terms.get(&name)) {
                self.ref_exported = true;
                return Some(r);
            }
        }
        if let Some(sub) = self.demand_std_package(p, name) {
            return Some(TermRef::Package(sub));
        }
        if self.may_bind_std(name) && self.sees_std_bindings_alone(p) {
            if let Some(bound) = self.std_bound_term(p, name) {
                return Some(bound);
            }
        }
        if self.sees_classpath() || self.std_bridges_into(p) {
            if let Some(bound) = self.std_bound_term(p, name) {
                return Some(bound);
            }
            // What the jars hold under the name, an extension of a package object entered with
            // it included (`inlined.into`, which `dsl`'s export forwards to); with several
            // workers, what another worker entered since the entries were read above.
            if self.load_pkg_member(p, name) || self.forked {
                if let Some(e) = self.syms.entry_named(self.interner, p, name) {
                    let lone_extension = match e.extensions.as_slice() {
                        [s] if lone_extension => Some(self.package_term(*s)),
                        _ => None,
                    };
                    return e.term.map(|s| self.package_term(s)).or(e.class.map(TermRef::Class)).or(e.pkg.map(TermRef::Package)).or(lone_extension);
                }
            }
            // Another module's top-level exports, its package objects entered now.
            if self.syms.pkg(p).has_exports() {
                if let Some(&r) = self.pkg_exports_of(p).as_ref().and_then(|e| e.terms.get(&name)) {
                    self.ref_exported = true;
                    return Some(r);
                }
            }
        }
        let obj = self.syms.pkg(p).package_object?;
        self.module_term(obj, name).or_else(|| self.package_object_inherited(obj, name))
    }

    /// The term of package `p` named `name` where its entries hold an export's type forwarder `a`
    /// of the name and no term: the package's own member of the name, which the jars may hold
    /// unread yet, before the companion of the class `a` forwards. dotty's package members are
    /// the package objects' and its own, every class file entered when the package completes
    /// (`PackageClassDenotation.computeMembersNamed`, `PackageLoader.enterClasses`), and a
    /// forwarder's companion is made at its owner's completion where no term of the name exists
    /// (`NamerOps.addConstructorProxies`): reading the forwarder first completes it, and its right
    /// side may name that member (`export HtmlTagOf.{Tag as HtmlTagOf}` beside `object
    /// HtmlTagOf`), a lookup inside the forwarder's own completion.
    fn exported_alias_pkg_term(&mut self, p: PkgId, name: Name, a: AliasId) -> Option<TermRef> {
        if (self.sees_classpath() || self.std_bridges_into(p)) && (self.load_pkg_member(p, name) || self.forked) {
                let own = self.syms.entry_named(self.interner, p, name).and_then(|e| e.term.map(|s| self.package_term(s)).or(e.class.map(TermRef::Class)).or(e.pkg.map(TermRef::Package)));
            if own.is_some() {
                return own;
            }
        }
        self.exported_alias_class(a).map(TermRef::Class)
    }

    /// A member the package object `obj` inherits, which is its package's as the object's own
    /// are (dotty's `PackageClassDenotation.computeMembersNamed`: the package objects'
    /// non-private members but `Any`'s and `Object`'s), whatever module the object came from.
    fn package_object_inherited(&mut self, obj: ClassId, name: Name) -> Option<TermRef> {
        // A package object whose completion is under way is passed over, as
        // `computeMembersNamed` passes over a package object `isCompleting`: its class's
        // completion, or its table's, whose parents may name a path through its own package
        // (`import p.sub.T; package object p extends T`, the file's imports then being read).
        // Under way on this worker: another worker's completion is waited for, as one worker's walk
        // reads it complete.
        if self.forked && self.syms.class(obj).state().get() == Completion::InProgress && !self.syms.class(obj).state().mine() {
            self.complete_class(obj);
        }
        let completing = self.syms.class(obj).state().get() == Completion::InProgress
            || self.export_stack.iter().any(|f| f.owner == super::exports::ExportOwner::Class(obj));
        if completing {
            return None;
        }
        let ty = self.types.class(obj, &[]);
        if let Some((s, _)) = self.find_member(ty, name) {
            let Owner::Class(owner) = self.syms.sym(s).owner else { return None };
            if owner == obj || owner == self.b.any_ref || self.syms.sym(s).mods & mods::PRIVATE != 0 {
                return None;
            }
            return Some(TermRef::ModuleMember(obj, s));
        }
        // An extension method a base declares, applied on the package object.
        for j in 1..self.syms.class_raw(obj).base_types.len() {
            let b = self.syms.class_raw(obj).base_types[j].0;
            self.complete_class(b);
            let found = self.syms.class_raw(b).extensions.iter().copied().find(|&e| self.syms.sym(e).name == name && self.syms.sym(e).mods & mods::PRIVATE == 0);
            if let Some(e) = found {
                return Some(TermRef::ModuleMember(obj, e));
            }
        }
        None
    }

    pub(super) fn program_source(&self, f: FileId) -> bool {
        !self.in_jar(f) && !self.is_body_file(f) && !self.source(f).is_std
    }

    /// Extension methods called `name` that the package `p` defines, exports or gets from the
    /// parents of its package object.
    #[inline]
    fn pkg_extensions(&mut self, p: PkgId, name: Name, out: &mut Vec<SymId>) {
        self.demand_std(p, name, crate::stdindex::TERM);
        let pkg = self.syms.pkg(p);
        if let Some(e) = self.syms.package_object_entry(p, name) {
            out.extend(e.extensions.iter().copied());
        }
        if let Some(obj) = pkg.package_object {
            // The object's own extensions are the package's through its entries, as their
            // selection admits them (`select_pkg_member`).
            let from = out.len();
            self.module_extensions(obj, name, out);
            let admitted: Vec<SymId> = self.syms.package_object_entry(p, name).map_or(Vec::new(), |e| e.extensions.clone());
            let mut k = from;
            while k < out.len() {
                if self.syms.sym(out[k]).owner == Owner::Class(obj) && !admitted.contains(&out[k]) {
                    out.remove(k);
                } else {
                    k += 1;
                }
            }
            // And those it inherits, the package's as its own are (dotty's
            // `PackageClassDenotation.computeMembersNamed`).
            for i in 1..self.syms.class_raw(obj).base_types.len() {
                let b = self.syms.class_raw(obj).base_types[i].0;
                self.complete_class(b);
                let found: Vec<SymId> = self.syms.class_raw(b).extensions.iter().copied().filter(|&s| self.syms.sym(s).name == name && !out.contains(&s)).collect();
                out.extend(found);
            }
        }
        self.note_pkg_selection(p, name, false);
        if !self.syms.pkg(p).has_exports() {
            return;
        }
        if let Some(list) = self.pkg_exports_of(p).as_ref().and_then(|e| e.extensions.get(&name)) {
            out.extend(list.iter().copied());
        }
    }

    /// A term that the object `c` defines, inherits or exports.
    /// A protected or qualified private (`private[q]`) member the object `c` inherits, which is
    /// in scope in the object's body as in a class's (dotty's `findRef` through the owner's
    /// `thisType.member`, a qualified private member being inherited), though no selection from
    /// outside finds it.
    fn inherited_protected(&mut self, c: ClassId, name: Name) -> Option<SymId> {
        self.complete_class(c);
        let self_ty = self.syms.this_type(c);
        let bare = std::mem::replace(&mut self.bare_lookup, true);
        let member = self.find_member(self_ty, name);
        self.bare_lookup = bare;
        member.map(|(s, _)| s).filter(|&s| {
            let info = self.syms.sym(s);
            info.mods & (crate::ast::mods::PROTECTED | crate::ast::mods::QUALIFIED) != 0
                || info.mods & crate::ast::mods::PRIVATE != 0 && self.has_access_scope(info.file, info.span.start)
        })
    }

    /// The class an export's type forwarder `a` names, whose companion it stands for as a term
    /// where no term of its name forwards one: the alias's constructor companion (dotty's
    /// `NamerOps.typeConstructorCompanion`, made for an `Exported` alias whose class has a
    /// constructor proxy), a case class's synthetic companion as teq has it, the class.
    pub(super) fn exported_alias_class(&mut self, a: AliasId) -> Option<ClassId> {
        if !self.syms.aliases[a.idx()].exported {
            return None;
        }
        // The class under the aliases it is forwarded through (`underlyingStableClassRef`).
        let TypeRef::Class(k) = self.forwarded_type_target(TypeRef::Alias(a))? else { return None };
        // An enum's class case has a synthetic companion as a case class has.
        (self.needs_constructor_proxy(k) || self.syms.class(k).kind == ClassKind::EnumCase).then_some(k)
    }

    /// The class whose companion an export's type forwarder of class `c`, its own or a base's,
    /// stands for under `name` (`exported_alias_class`): none for a class with no export clause
    /// among its ancestors, the most, told by its flags.
    #[inline]
    pub(super) fn class_exported_alias_term(&mut self, c: ClassId, name: Name) -> Option<ClassId> {
        let info = self.syms.class(c);
        if !info.has_exports && !info.inherits_exports {
            return None;
        }
        self.class_exported_alias_term_now(c, name)
    }

    /// A class not complete has no forwarders yet, nor its bases known: none, the lookup forcing
    /// no completion.
    #[inline(never)]
    fn class_exported_alias_term_now(&mut self, c: ClassId, name: Name) -> Option<ClassId> {
        let info = self.syms.class_done(c)?;
        let bases: Vec<ClassId> = info.base_types.iter().map(|&(b, _)| b).collect();
        let a = bases.into_iter().find_map(|b| self.syms.class(b).type_aliases.get(&name).copied())?;
        self.exported_alias_class(a)
    }

    /// What a term reference names, followed through the stable forwarders it is, where the end
    /// is an object or a top-level definition, whose path does not depend on the way to it.
    pub(super) fn forwarded_term_target(&mut self, r: TermRef) -> Option<SymId> {
        let mut s = r.sym()?;
        for _ in 0..16 {
            if !self.syms.sym(s).stable {
                break;
            }
            match self.syms.forward_of(s) {
                Some(fwd) => s = fwd.target,
                None => match self.pickled_forward_target(s) {
                    Some(target) => s = target,
                    None => break,
                },
            }
        }
        let info = self.syms.sym(s);
        let static_end = match info.owner {
            Owner::Package(_) => true,
            Owner::Class(k) => matches!(info.kind, SymKind::Object(_)) && self.syms.class(k).kind == ClassKind::Object && !self.is_inner_class(k),
            Owner::Local => false,
        };
        static_end.then_some(s)
    }

    /// Whether `s` is another module's export forwarder, read from its pickle (`EXPORTED`).
    pub(super) fn is_pickled_forwarder(&self, s: SymId) -> bool {
        self.loaded.as_ref().is_some_and(|l| l.exported_members.contains_key(&s))
    }

    /// What another module's stable forwarder names, read from its pickle: the member its result's
    /// singleton selects (dotty's `Namer.addForwarder`, `ExprType(path.tpe.select(sym))`), an
    /// object by its module val.
    fn pickled_forward_target(&mut self, s: SymId) -> Option<SymId> {
        if !self.is_pickled_forwarder(s) {
            return None;
        }
        let ret = self.sig_of(s).ret;
        match self.types.get(ret) {
            Type::Term(m) => Some(m),
            Type::Class(k, _) if self.syms.class(k).kind == ClassKind::Object => self.syms.class(k).module_sym,
            _ => None,
        }
    }

    /// What a type reference names, followed through the aliases that are another type under a
    /// new name (an export's type forwarder `type T = [X] =>> p.T[X]`, `type L[A] = List[A]`) to a
    /// class or an alias by identity: dotty's `isSameRef` of two references each a subtype of the
    /// other. A member through a class's `this` is its base's alias.
    pub(super) fn forwarded_type_target(&mut self, r: TypeRef) -> Option<TypeRef> {
        let mut r = r;
        for _ in 0..16 {
            let a = match r {
                // A type member of an imported value's class (`import helpers.*`).
                TypeRef::ValueMember(v, n) => {
                    let ty = self.import_value_ret(v);
                    let c = self.class_of(ty)?;
                    let info = self.syms.class_done(c)?;
                    info.base_types.iter().find_map(|&(b, _)| self.syms.class(b).type_aliases.get(&n).copied())?
                }
                TypeRef::Member(c, n) => {
                    let info = self.syms.class_done(c)?;
                    info.base_types.iter().find_map(|&(b, _)| self.syms.class(b).type_aliases.get(&n).copied())?
                }
                TypeRef::Alias(a) => a,
                other => return Some(other),
            };
            self.complete_alias(a);
            let info = &self.syms.aliases[a.idx()];
            if info.bounds.is_some() {
                return Some(TypeRef::Alias(a));
            }
            // The right side over the alias's parameters, or a forwarder's lambda over its own.
            let own: Vec<TypeId> = info.tparams.iter().map(|&q| self.types.param(q)).collect();
            let (body, params) = match self.types.get(info.rhs) {
                Type::Lambda(ps, body) if own.is_empty() => (body, self.types.items(ps).to_vec()),
                _ => (info.rhs, own),
            };
            let (head, args) = match self.types.get(body) {
                Type::Alias(b, args) => (TypeRef::Alias(b), args),
                Type::Class(k, args) => (TypeRef::Class(k), args),
                Type::Ctor(k) if params.is_empty() => return Some(TypeRef::Class(k)),
                _ => return Some(TypeRef::Alias(a)),
            };
            if self.types.items(args).len() != params.len() || self.types.items(args).iter().zip(&params).any(|(&x, &y)| !self.same_type(x, y)) {
                return Some(TypeRef::Alias(a));
            }
            r = head;
        }
        None
    }

    /// The class whose companion an export's type forwarder of a class of `c`'s self type stands
    /// for under `name`: a member of the self type, found through `this` (dotty's `findRef`;
    /// lila's `AssetFullHelper`, `self: AssetHelper & I18nHelper =>`, applying the `Esm` that
    /// `AssetHelper` exports).
    fn self_type_exported_alias_term(&mut self, c: ClassId, name: Name) -> Option<ClassId> {
        let declared = self.syms.class(c).declared_self?;
        let mut parts: Vec<TypeId> = vec![declared];
        while let Some(t) = parts.pop() {
            match self.types.get(t) {
                Type::Class(k, _) if k != c => {
                    if let Some(found) = self.class_exported_alias_term(k, name) {
                        return Some(found);
                    }
                }
                Type::Inter(a, b) => parts.extend([b, a]),
                _ => {}
            }
        }
        None
    }

    pub fn module_term(&mut self, c: ClassId, name: Name) -> Option<TermRef> {
        if let Some(r) = self.predef_std_term(c, name) {
            return Some(r);
        }
        self.complete_loaded_module(c);
        let info = self.syms.class(c);
        if let Some(&s) = info.members.get(&name) {
            return match self.settled(c, name, s) {
                Some(settled) => Some(TermRef::ModuleMember(c, settled)),
                None => self.module_term(c, name),
            };
        }
        if let Some(&n) = info.nested.get(&name) {
            if !self.skip_proxy(n) {
                return Some(TermRef::Class(n));
            }
        }
        // A proxy stands where no member of the name does (`NamerOps.addConstructorProxies`'s
        // `memberExists`), inherited ones included.
        if let Some(n) = self.inherited_nested_class(c, name).filter(|&n| !self.skip_proxy(n)) {
            let module_ty = self.types.class(c, &[]);
            if self.find_member(module_ty, name).is_none() {
                return Some(if self.outer_class(n).is_some() { TermRef::ModuleClass(c, n) } else { TermRef::Class(n) });
            }
        }
        if let Some(k) = self.class_exported_alias_term(c, name) {
            return Some(TermRef::Class(k));
        }
        if let Some(r) = self.exports_of(c).and_then(|e| e.terms.get(&name).copied()) {
            self.ref_exported = true;
            return Some(r);
        }
        if self.extension_call_head {
            return self.module_extension_term(c, name);
        }
        // A std object standing for a JDK class takes the class's statics it leaves out when one
        // is asked for, through an import (`import java.lang.Character.*` then `getType`) as
        // through a selection: on the JVM alone, where the JDK class is what runs; elsewhere the
        // std's platform layer is all there is (a JavaScript build of scala-library's bodies
        // would take `Arrays.compare`, which the layer does not implement).
        if self.jvm && self.loaded.is_some() && self.syms.class(c).def.is_some() && self.java_member_miss(c) {
            return self.module_term(c, name);
        }
        None
    }

    /// An extension method of the object `c` named by an application's head (`tag(x)` with `tag`
    /// imported from `c` or `c`'s own): a term of `c` like any method, as dotty's `findRef` binds
    /// it, applied as its selection on `c` is (`Syntax.tag(x)`).
    #[cold]
    #[inline(never)]
    fn module_extension_term(&mut self, c: ClassId, name: Name) -> Option<TermRef> {
        if self.syms.class(c).extensions.is_empty() && self.exports_of(c).is_none() {
            return None;
        }
        let mut found = Vec::new();
        self.module_extensions(c, name, &mut found);
        // One the object declares or inherits; an exported one is another object's.
        let declared = found.into_iter().find(|&e| {
            let Owner::Class(o) = self.syms.sym(e).owner else { return false };
            self.syms.class(c).base_types.iter().any(|&(b, _)| b == o) && self.is_given_accessible(e)
        })?;
        Some(TermRef::ModuleMember(c, declared))
    }

    /// An extension method a class body sees named by an application's head: the class's own or
    /// one its bases declare, applied on the class's instance (`this.tag(x)`).
    #[cold]
    #[inline(never)]
    fn class_extension_term(&mut self, c: ClassId, name: Name) -> Option<TermRef> {
        for j in 0..self.syms.class_raw(c).base_types.len() {
            let b = self.syms.class_raw(c).base_types[j].0;
            self.complete_class(b);
            let found = self.syms.class_raw(b).extensions.iter().copied().find(|&s| self.syms.sym(s).name == name);
            if let Some(e) = found.filter(|&e| self.is_given_accessible(e)) {
                return Some(TermRef::This(c, e));
            }
        }
        None
    }

    /// An extension method of the class of an imported stable value named by an application's
    /// head, applied on the value (`v.tag(x)`).
    #[cold]
    #[inline(never)]
    fn value_extension_term(&mut self, v: ValueImport, name: Name) -> Option<TermRef> {
        let mut found = Vec::new();
        self.value_extensions(v, name, &mut found);
        let e = found.into_iter().find(|&e| self.is_given_accessible(e))?;
        Some(TermRef::ValueMember(v, e))
    }

    /// Whether a type's term path (`A` of `A.T`) is rooted otherwise than in an enclosing class's
    /// `this` (`external_opaque_result`'s rule for a written type).
    /// `A.T[X]` of an opaque type whose definition is visible here, written through a path whose
    /// root is no enclosing `this`: dotty's external reference, as `A.T` is (`TyExpr::Select`).
    #[cold]
    #[inline(never)]
    fn applied_external_opaque(&mut self, f: TyExprId, t: TypeId) -> TypeId {
        let TyExpr::Select(q, _) = self.cur_ast().ty(f) else { return t };
        let Type::Class(c, _) = self.types.get(t) else { return t };
        if !self.transparent.contains(&c) || self.types.is_path_class(c) || !self.type_path_root_external(q, 0) {
            return t;
        }
        self.mark_external_opaques(t, &[c], 0)
    }

    fn type_path_root_external(&mut self, q: TyExprId, depth: u32) -> bool {
        if depth > 32 {
            return false;
        }
        match self.cur_ast().ty(q) {
            TyExpr::Select(_, names::THIS) => false,
            TyExpr::Select(inner, _) => self.type_path_root_external(inner, depth + 1),
            TyExpr::Name(n) => {
                let exported = self.ref_exported;
                let r = self.lookup_term(n);
                self.ref_exported = exported;
                matches!(r, Some(TermRef::Global(_) | TermRef::ModuleMember(..) | TermRef::ValueMember(..) | TermRef::Class(_) | TermRef::Package(_)))
            }
            _ => false,
        }
    }

    pub fn lookup_term(&mut self, name: Name) -> Option<TermRef> {
        self.lookup_term_at_opt(name, None)
    }

    /// Reports a reference that Scala's binding precedence leaves ambiguous at `span`.
    pub fn lookup_term_at(&mut self, name: Name, span: Span) -> Option<TermRef> {
        self.lookup_term_at_opt(name, Some(span))
    }

    fn lookup_term_at_opt(&mut self, name: Name, span: Option<Span>) -> Option<TermRef> {
        // Whether the name resolves through an export (`note_written_ref`), this lookup's alone.
        self.ref_exported = false;
        if name == names::ROOT {
            return Some(TermRef::Package(ROOT_PKG));
        }
        if let Some(r) = self.lookup::<TermRef>(name, span) {
            if let (true, TermRef::Local(local)) = (self.unused.on(), r) {
                self.mark_alias_read(local);
            }
            // A class's name, or an application's head: a proxy or a made companion it may be.
            if matches!(r, TermRef::Class(_) | TermRef::ValueClass(..) | TermRef::ModuleClass(..)) || (self.extension_call_head && !matches!(r, TermRef::Local(_))) {
                return Some(self.found_term_proxy(name, r, span));
            }
            return Some(r);
        }
        // Without a jar that defines `scala.Predef`, what it holds in source is the std's package
        // `scala`, as the loader reads a library body's `Predef.x`.
        if name == names::PREDEF && self.program_source(self.env.file) && self.loaded.as_ref().map_or(true, |l| l.predef.is_none()) {
            return Some(TermRef::Package(self.b.scala_pkg));
        }
        TermRef::root_package(self, name)
    }

    /// What a found binding stands for where it may be a constructor proxy or a companion the
    /// typer made, apart from the lookup's path, which most names take without either.
    #[cold]
    #[inline(never)]
    fn found_term_proxy(&mut self, name: Name, r: TermRef, span: Option<Span>) -> TermRef {
        // A constructor proxy outside an application gives way to a binding it shadows.
        if let TermRef::Class(c) | TermRef::ValueClass(_, c) | TermRef::ModuleClass(_, c) = r {
            if self.is_constructor_proxy(c) {
                return self.proxy_or_shadowed(name, r, c, span);
            }
        }
        // The companion the typer made for a case class, applied: its synthesized `apply`, the
        // class's creation (`Desugar.classDef`), taken as the class's.
        if self.extension_call_head {
            if let Some(k) = self.made_companion_case(r) {
                // Through what named it: an object's member is the class's proxy on it, an
                // imported value's on that value.
                return match r {
                    TermRef::ModuleMember(c, _) => TermRef::ModuleClass(c, k),
                    TermRef::ValueMember(v, _) => TermRef::ValueClass(v, k),
                    _ => TermRef::Class(k),
                };
            }
        }
        r
    }

    /// The case class whose companion the typer made (`ClassInfo::made_companion`) that the
    /// binding `r` names: the object, or the val of one nested in a class.
    #[inline]
    fn made_companion_case(&self, r: TermRef) -> Option<ClassId> {
        // A local case class has no companion made for it: a local binding is none.
        let s = match r {
            TermRef::Global(s) | TermRef::ModuleMember(_, s) | TermRef::This(_, s) | TermRef::ValueMember(_, s) => s,
            _ => return None,
        };
        let info = self.syms.sym(s);
        let m = match info.kind {
            SymKind::Object(m) => m,
            // The val of a companion nested in a class: lazy, of no definition.
            SymKind::Val if info.def.is_none() && info.mods & mods::LAZY != 0 => match self.types.get(self.types.strip_nested(info.sig.as_ref()?.ret)) {
                Type::Class(m, _) if self.syms.class(m).inner_object == Some(s) => m,
                _ => return None,
            },
            _ => return None,
        };
        let info = self.syms.class(m);
        if !info.made_companion || self.syms.class(m).def.is_some() {
            return None;
        }
        info.companion.filter(|&k| self.syms.class(k).kind == ClassKind::Class)
    }

    /// Whether the term `c` is named by is its constructor proxy (`NamerOps.addConstructorProxies`,
    /// a `PhantomSymbol`): a class with no companion; a case class's synthetic companion is a
    /// real object.
    pub(super) fn is_constructor_proxy(&self, c: ClassId) -> bool {
        self.needs_constructor_proxy(c) && self.syms.class(c).mods & mods::CASE == 0
    }

    /// A constructor proxy, or the binding it shadows (dotty's `Typer.checkNotShadowed`): where
    /// the name is no application's head, the binding; at an application's head, the proxy, an
    /// error where the binding has a method alternative that is no accessor or an `apply` such a
    /// method (`ConstrProxyShadows`); apart from the lookup's path, which most names take without
    /// one.
    #[cold]
    #[inline(never)]
    fn proxy_or_shadowed(&mut self, name: Name, r: TermRef, c: ClassId, span: Option<Span>) -> TermRef {
        // The lean std's own bodies take its classes' proxies: what a jar's package object adds
        // to package `scala` (scala-library's `val Range`) is no scope they were written in.
        if self.source(self.env.file).is_std {
            return r;
        }
        let Some(shadowed) = self.shadowed_by_proxy(name) else { return r };
        if !self.extension_call_head {
            return shadowed;
        }
        if let Some(span) = span {
            if let Some(what) = self.shadowed_applicable(shadowed) {
                let owner = self.syms.class(c).owner;
                let msg = format!(
                    "Reference to constructor proxy for {}{}\nshadows outer reference to {}\n\nThe instance needs to be created with an explicit `new`.",
                    self.class_description(c),
                    self.located_in(owner),
                    what
                );
                self.error(span, msg);
            }
        }
        r
    }

    /// The binding a constructor proxy shadows, described as dotty's `showLocated` shows it,
    /// where it has a method alternative that is no accessor (`hasAltWith(is(Method, butNot =
    /// Accessor))`) or an `apply` member that is one; none otherwise (a plain `val`).
    fn shadowed_applicable(&mut self, shadowed: TermRef) -> Option<String> {
        let (word, name, owner, ty) = match shadowed {
            TermRef::Class(k) | TermRef::ValueClass(_, k) | TermRef::ModuleClass(_, k) => {
                let info = self.syms.class(k);
                // A case class's synthetic companion has its `apply`.
                if info.kind == ClassKind::Object || info.mods & mods::CASE != 0 {
                    let ty = (info.kind == ClassKind::Object).then(|| self.types.class(k, &[]));
                    ("object", info.name, info.owner, ty)
                } else {
                    return None;
                }
            }
            _ => {
                let s = shadowed.sym()?;
                let method = |t: &Self, a: SymId| t.syms.sym(a).kind == SymKind::Def;
                let is_method = method(self, s) || self.syms.alternatives(s).is_some_and(|alts| alts.iter().any(|&a| method(self, a)));
                let info = self.syms.sym(s);
                let (name, owner, kind) = (info.name, info.owner, info.kind);
                if is_method {
                    return Some(format!("method {}{}", self.name_str(name), self.located_in(owner)));
                }
                match kind {
                    SymKind::Object(k) => ("object", name, owner, Some(self.types.class(k, &[]))),
                    SymKind::Var => ("variable", name, owner, Some(self.sig_of(s).ret)),
                    SymKind::Val | SymKind::Param | SymKind::Given | SymKind::EnumValue(_) => ("value", name, owner, Some(self.sig_of(s).ret)),
                    _ => return None,
                }
            }
        };
        let has_apply = match ty {
            None => true,
            Some(t) => self.find_member(t, names::APPLY).is_some_and(|(m, _)| {
                self.syms.sym(m).kind == SymKind::Def || self.syms.alternatives(m).is_some_and(|alts| alts.iter().any(|&a| self.syms.sym(a).kind == SymKind::Def))
            }),
        };
        has_apply.then(|| format!("{} {}{}", word, self.name_str(name), self.located_in(owner)))
    }

    /// ` in <owner>` of dotty's `showLocated`, a class's or a package's.
    pub(super) fn located_in(&self, owner: Owner) -> String {
        match owner {
            Owner::Class(k) => format!(" in {}", self.class_description(k)),
            Owner::Package(p) if p != ROOT_PKG => format!(" in package {}", self.package_display(p)),
            _ => String::new(),
        }
    }

    /// SLS 2: a definition of the scope beats its imports, a named import beats a wildcard of the
    /// same scope, an inner scope shadows outer bindings of the same or lower precedence, and
    /// an import cannot shadow a definition or a more specific import of an enclosing scope;
    /// package members from other files come last. Imports of a scope stand in `Env::imports`
    /// with the depth of that scope's frame plus one, the file's at depth 0.
    #[inline(always)]
    fn lookup<R: Binding>(&mut self, name: Name, span: Option<Span>) -> Option<R> {
        let n_local = self.env.imports.len();
        let mut next = 0;
        let mut hit: Option<(R, ResolvedImport, usize)> = None;
        // The import a hit uses (`unused.rs`): `hit`'s own, or a named import of an enclosing
        // scope that brings what an inner wildcard brought, as CheckUnused's precedence has it.
        let mut used: Option<ResolvedImport> = None;
        let mut innermost_class = true;
        for i in (0..self.env.frames.len()).rev() {
            if let Some(r) = R::in_frame(self, i, innermost_class, name) {
                if let Some((h, prev, scope)) = hit {
                    if scope != usize::MAX && !R::same(self, h, r) {
                        self.ambiguous_reference(name, span, Bound::Frame(i), prev);
                    }
                } else if R::IS_TERM && next > 0 && span.is_some() {
                    if let Some(imp) = self.inner_import_of_extension(name, next) {
                        self.ambiguous_reference(name, span, Bound::Frame(i), imp);
                    }
                }
                if let (Some(span), true) = (span, R::inherited(self, r, i)) {
                    self.check_inherited_shadowing(name, span, i);
                }
                if self.unused.on() {
                    self.mark_hiding_in_scope(name, next, i);
                }
                return Some(r);
            }
            if matches!(self.env.frames[i], Frame::Class(_) | Frame::Ctor(_)) {
                innermost_class = false;
            }
            while next < n_local {
                let imp = self.import_at(next);
                if (imp.depth as usize) <= i {
                    break;
                }
                next += 1;
                self.import_binding(imp, name, i + 1, &mut hit, &mut used, span);
            }
        }
        let n_imports = self.import_count();
        for i in n_local..n_imports {
            let imp = self.import_at(i);
            self.import_binding(imp, name, 0, &mut hit, &mut used, span);
        }
        let chain = self.pkg_chain();
        let file = self.env.file;
        if let Some(r) = R::in_pkg(self, chain[0], name) {
            if R::file(self, r) == Some(file) {
                if let Some((h, prev, scope)) = hit {
                    if scope != 0 && scope != usize::MAX && !R::same(self, h, r) {
                        self.ambiguous_reference(name, span, Bound::Pkg(chain[0]), prev);
                    }
                }
                return Some(r);
            }
            if hit.is_none() {
                return Some(r);
            }
        }
        if let Some((h, imp, _)) = hit {
            if self.unused.on() && !self.defined_in_enclosing_package(h, name, &chain) {
                self.mark_import(used.unwrap_or(imp));
            }
            return Some(h);
        }
        for &p in &chain[1..] {
            // `scala.Predef` is imported around everything else, as one of scalac's root imports,
            // unless an explicit import of it takes that away; the lean std defines its members
            // in package `scala`.
            let mut found = None;
            if p == self.b.scala_pkg {
                // The root import of `Predef` leaves `any2stringadd` out (`ImportInfo`'s
                // `any2stringadd as _` on `rootImport`): an explicit import brings it.
                if name == names::ANY2STRINGADD {
                    continue;
                }
                let predef_member = self.b.predef_names.contains(&name);
                let jar_predef = self.loaded.as_ref().map_or(false, |l| l.predef.is_some());
                let unimported = (predef_member || jar_predef) && self.predef_unimported();
                if !unimported {
                    if let Some(r) = self.predef_import().and_then(|imp| R::via_import(self, imp, name)) {
                        return Some(r);
                    }
                }
                if !(unimported && predef_member) {
                    found = R::in_pkg(self, p, name);
                }
            } else {
                found = R::in_pkg(self, p, name);
            }
            // A top-level package hides a member of the same name in `scala` (the package `util`,
            // scala-library's annotation `main`), which only the root import brings, as in scalac;
            // the standard library is kept away from user packages.
            if p == self.b.scala_pkg && !self.source(file).is_std {
                if let Some(r) = R::root_package(self, name) {
                    return Some(r);
                }
            }
            if found.is_some() {
                return found;
            }
        }
        None
    }

    /// Whether what an import brought is a definition of a package the file's clauses enclose
    /// its code in, which CheckUnused takes before any import: a package, or a member defined in
    /// this file (one of another file is below an import).
    #[cold]
    fn defined_in_enclosing_package<R: Binding>(&mut self, h: R, name: Name, chain: &[PkgId]) -> bool {
        if R::package(h).is_some_and(|p| self.enclosing_package_member(p)) {
            return true;
        }
        // Only a definition of this file (the `package p:` blocks of a file are units of their
        // own, of the file's path) is asked of the packages, whose lookup of a name they lack
        // reads the class path.
        let file = self.env.file;
        let Some(defined) = R::file(self, h) else { return false };
        if defined != file && self.source(defined).path != self.source(file).path {
            return false;
        }
        chain[1..].iter().any(|&p| R::in_pkg(self, p, name).is_some_and(|r| R::same(self, r, h)))
    }

    /// An import among the first `upto` of the enclosing scopes that brings an extension method
    /// called `name`, which scalac's imports bring as a term like any other method. The std's
    /// extensions stand in for scala-library's implicit classes and given instances, whose
    /// methods no wildcard import brings.
    #[cold]
    fn inner_import_of_extension(&mut self, name: Name, upto: usize) -> Option<ResolvedImport> {
        let mut found = Vec::new();
        for k in 0..upto {
            let imp = self.import_at(k);
            if self.import_hides(imp, name) {
                continue;
            }
            match imp.target {
                ImportTarget::ClassAll(c) if imp.name.is_none() => self.module_extensions(c, name, &mut found),
                ImportTarget::ValueAll(v) if imp.name.is_none() => self.value_extensions(v, name, &mut found),
                ImportTarget::ValueMember(v, orig) if imp.name == Some(name) => self.value_extensions(v, orig, &mut found),
                ImportTarget::ClassMember(c, orig) if imp.name == Some(name) => self.module_extensions(c, orig, &mut found),
                ImportTarget::PkgAll(p) if imp.name.is_none() => self.pkg_extensions(p, name, &mut found),
                ImportTarget::PkgMember(p, orig) if imp.name == Some(name) => self.pkg_extensions(p, orig, &mut found),
                _ => {}
            }
            found.retain(|&e| !self.source(self.syms.sym(e).file).is_std);
            if !found.is_empty() {
                return Some(imp);
            }
        }
        None
    }

    /// The wildcard import of `scala.Predef` that every file has when a classpath supplies it.
    #[inline]
    pub(super) fn predef_import(&self) -> Option<ResolvedImport> {
        let predef = self.loaded.as_ref()?.predef?;
        Some(ResolvedImport { name: None, target: ImportTarget::ClassAll(predef), hidden: ast::ListRef::EMPTY, bound: None, depth: 0, stmt: u32::MAX, unimports_predef: None, sel: super::unused::SelRef::NONE })
    }

    /// Inlined into `lookup` whatever its size: the per-import loop of every lookup, where an
    /// outlined call cost a check 0.4% of its instructions.
    #[inline(always)]
    fn import_binding<R: Binding>(
        &mut self,
        imp: ResolvedImport,
        name: Name,
        scope: usize,
        hit: &mut Option<(R, ResolvedImport, usize)>,
        used: &mut Option<ResolvedImport>,
        span: Option<Span>,
    ) {
        if self.import_hides(imp, name) {
            if self.unused.on() {
                self.mark_hiding(imp, name);
            }
            return;
        }
        let Some(r) = R::via_import(self, imp, name) else { return };
        let Some((h, prev, prev_scope)) = *hit else {
            *hit = Some((r, imp, scope));
            return;
        };
        if prev_scope == usize::MAX || R::same(self, h, r) {
            // CheckUnused takes a named import over a wildcard whatever their nesting: the
            // first named import that brings what the hit is uses it.
            if self.unused.on() && prev_scope != usize::MAX && imp.name.is_some() && prev.name.is_none() && used.is_none() {
                *used = Some(imp);
            }
            return;
        }
        let (wild, prev_wild) = (imp.name.is_none(), prev.name.is_none());
        let conflict = if wild { prev_wild && prev_scope == scope } else { prev_wild || prev_scope == scope };
        if conflict && span.is_some() {
            self.ambiguous_reference(name, span, Bound::Import(imp), prev);
            // An ambiguity between imports uses both.
            self.mark_import(imp);
            *hit = Some((h, prev, usize::MAX));
        }
    }

    /// Scala 3's rule that a member inherited in an inner class does not shadow a definition of
    /// an enclosing scope: such a reference is ambiguous, as scalac reports it.
    #[cold]
    fn check_inherited_shadowing(&mut self, name: Name, span: Span, inner: usize) {
        for j in (0..inner).rev() {
            let defined = match &self.env.frames[j] {
                Frame::Locals { names, .. } => names.iter().any(|&(n, _)| n == name).then(|| "an enclosing scope".to_string()),
                Frame::Ctor(_) => None,
                Frame::Class(k) => {
                    let k = *k;
                    let own = self.syms.class(k).members.get(&name).map_or(false, |&s| self.syms.sym(s).owner == Owner::Class(k))
                        || self.syms.class(k).nested.contains_key(&name);
                    own.then(|| self.class_description(k))
                }
            };
            if let Some(place) = defined {
                let Frame::Class(k) = self.env.frames[inner] else { return };
                let msg = format!(
                    "Reference to {} is ambiguous.\nIt is both defined in {}\nand inherited subsequently in {}",
                    self.name_str(name),
                    place,
                    self.class_description(k)
                );
                self.error(span, msg);
                return;
            }
        }
    }

    /// `outer` was found after the import `inner`, which therefore cannot shadow it. One report
    /// per lookup: a hit whose scope is `usize::MAX` has been reported.
    #[cold]
    fn ambiguous_reference(&mut self, name: Name, span: Option<Span>, outer: Bound, inner: ResolvedImport) {
        let Some(span) = span else { return };
        let outer = match outer {
            Bound::Frame(i) => match self.env.frames[i] {
                Frame::Class(c) | Frame::Ctor(c) => format!("defined in {}", self.class_description(c)),
                Frame::Locals { .. } => "defined in an enclosing scope".to_string(),
            },
            Bound::Pkg(p) => format!("defined in package {}", self.pkg_description(p)),
            Bound::Import(imp) => format!("{} by {}", self.import_kind(imp), self.import_text(imp)),
        };
        let msg = format!(
            "reference to {} is ambiguous: it is both {} and {} subsequently by {}",
            self.name_str(name),
            outer,
            self.import_kind(inner),
            self.import_text(inner)
        );
        self.error(span, msg);
    }

    fn import_kind(&self, imp: ResolvedImport) -> &'static str {
        if imp.name.is_some() { "imported by name" } else { "imported" }
    }

    fn import_text(&self, imp: ResolvedImport) -> String {
        let (prefix, member) = match imp.target {
            ImportTarget::PkgAll(p) => (self.pkg_description(p), "*".to_string()),
            ImportTarget::PkgGivens(p) => (self.pkg_description(p), "given".to_string()),
            ImportTarget::PkgMember(p, n) => (self.pkg_description(p), self.name_str(n)),
            ImportTarget::ClassAll(c) => (self.class_path(c), "*".to_string()),
            ImportTarget::ClassGivens(c) => (self.class_path(c), "given".to_string()),
            ImportTarget::ClassMember(c, n) => (self.class_path(c), self.name_str(n)),
            ImportTarget::ValueAll(v) => (self.sym_path(self.import_values[v.0 as usize].0), "*".to_string()),
            ImportTarget::ValueMember(v, n) => (self.sym_path(self.import_values[v.0 as usize].0), self.name_str(n)),
            ImportTarget::ValueGivens(v) => (self.sym_path(self.import_values[v.0 as usize].0), "given".to_string()),
            ImportTarget::UnimportPredef => ("Predef".to_string(), "_".to_string()),
            ImportTarget::Unresolved => ("<unresolved>".to_string(), "_".to_string()),
        };
        format!("import {}.{}", prefix, member)
    }

    pub(super) fn pkg_description(&self, p: PkgId) -> String {
        if p == ROOT_PKG {
            return "<empty>".to_string();
        }
        let info = self.syms.pkg(p);
        match info.parent.filter(|&parent| parent != ROOT_PKG) {
            Some(parent) => format!("{}.{}", self.pkg_description(parent), self.name_str(info.name)),
            None => self.name_str(info.name),
        }
    }

    pub fn class_path(&self, c: ClassId) -> String {
        let info = self.syms.class(c);
        match info.owner {
            Owner::Class(o) => format!("{}.{}", self.class_path(o), self.name_str(info.name)),
            Owner::Package(p) if p != ROOT_PKG => format!("{}.{}", self.pkg_description(p), self.name_str(info.name)),
            _ => self.name_str(info.name),
        }
    }

    fn is_given_ref(&self, r: TermRef) -> bool {
        r.sym().map_or(false, |s| self.syms.sym(s).kind == SymKind::Given)
    }

    /// Extension methods called `name` that the class `c` defines, inherits (objects) or exports.
    pub fn module_extensions(&mut self, c: ClassId, name: Name, out: &mut Vec<SymId>) {
        self.complete_loaded_module(c);
        let info = self.syms.class(c);
        out.extend(info.extensions.iter().copied().filter(|&s| self.syms.sym(s).name == name));
        if let Some(exports) = self.exports_of(c) {
            if let Some(list) = exports.extensions.get(&name) {
                out.extend(list.iter().copied());
            }
        }
    }

    /// Extension methods called `name` of the class of an imported stable value and its bases.
    fn value_extensions(&mut self, v: ValueImport, name: Name, out: &mut Vec<SymId>) {
        let Some(c) = self.import_value_class(v) else { return };
        // The bases' classes and members alone: the records' ids, read raw (a metadata-only read).
        for i in 0..self.syms.class_raw(c).base_types.len() {
            let b = self.syms.class_raw(c).base_types[i].0;
            self.complete_class(b);
            out.extend(self.syms.class_raw(b).extensions.iter().copied().filter(|&s| self.syms.sym(s).name == name));
        }
    }

    /// The class of an imported stable value's type.
    pub(super) fn import_value_class(&mut self, v: ValueImport) -> Option<ClassId> {
        let ty = self.import_value_ret(v);
        let ty = self.zonk(ty);
        let c = self.class_of(ty)?;
        self.complete_class(c);
        Some(c)
    }

    /// Extension methods named `name` that are lexically visible.
    pub fn lexical_extensions(&mut self, name: Name) -> Vec<SymId> {
        self.lexical_extensions_counted(name).0
    }

    /// `lexical_extensions`, with how many imports brought one: two or more may be alternatives
    /// of dotty's `findRef` (`import_alternatives`).
    pub(super) fn lexical_extensions_counted(&mut self, name: Name) -> (Vec<SymId>, u32) {
        let mut out = Vec::new();
        let mut imports = 0;
        for i in (0..self.env.frames.len()).rev() {
            self.frame_extensions(i, name, &mut out);
        }
        let n_imports = self.import_count();
        for i in 0..n_imports {
            let imp = self.import_at(i);
            if self.import_hides(imp, name) {
                continue;
            }
            let before = out.len();
            self.import_extensions(imp, name, &mut out);
            imports += (out.len() > before) as u32;
        }
        for &p in self.pkg_chain().iter() {
            self.pkg_extensions(p, name, &mut out);
        }
        if let Some(predef) = self.loaded.as_ref().and_then(|l| l.predef) {
            self.module_extensions(predef, name, &mut out);
        }
        // A private or protected extension is a candidate where its member would be reachable.
        out.retain(|&s| self.is_given_accessible(s));
        (out, imports)
    }

    /// The extension methods called `name` that the frame `i` defines. Inlined into the walks,
    /// which ask every frame of every extension selection.
    #[inline(always)]
    fn frame_extensions(&mut self, i: usize, name: Name, out: &mut Vec<SymId>) {
        match &self.env.frames[i] {
            Frame::Class(c) => {
                let c = *c;
                self.module_extensions(c, name, out);
                // A class body sees the extensions its bases declare (scalatest's
                // `shouldBe`, an extension of the `Matchers` trait a suite mixes in).
                if self.syms.class(c).kind != ClassKind::Object {
                    for j in 1..self.syms.class_raw(c).base_types.len() {
                        let b = self.syms.class_raw(c).base_types[j].0;
                        self.complete_class(b);
                        out.extend(self.syms.class_raw(b).extensions.iter().copied().filter(|&s| self.syms.sym(s).name == name));
                    }
                }
            }
            // A class's constructor frame names nothing: its extensions and its bases' are not in scope.
            Frame::Ctor(_) => {}
            Frame::Locals { names, .. } => {
                for &(n, s) in names.iter() {
                    if n == name && self.syms.sym(s).is_extension {
                        out.push(s);
                    }
                }
            }
        }
    }

    /// dotty's `findRef` for the extension method a selection names (`tryExtension`, which asks
    /// for the flag `ExtensionMethod`): the extensions called `name` of the nearest scope that
    /// defines or imports one, in `lookup`'s order (a frame's definitions, then the imports of
    /// its scope, outwards; the file's package's in the file, the file's imports, the enclosing
    /// packages; `Predef`), with how many
    /// imports of that scope brought one (`import_alternatives`). An outer scope's are hidden
    /// whatever their receivers: where the nearest's do not apply, the receiver's implicit scope
    /// is searched (`inferView`), not the enclosing scopes. The extensions of package `scala`
    /// follow apart: the std's stand there for the members of builtin types and for
    /// scala-library's implicit classes of `Predef`, which that search finds whatever the lexical
    /// scope holds.
    pub(super) fn nearest_extensions_counted(&mut self, name: Name) -> (Vec<SymId>, u32) {
        let mut out = Vec::new();
        let mut imports = 0;
        let n_local = self.env.imports.len();
        let mut next = 0;
        let scala_pkg = self.b.scala_pkg;
        // Whether the walk read package `scala`'s, which then are not added apart.
        let mut scala_read = false;
        'nearest: {
            // Without imports inside the file's scopes the frames alone, the common case: the walk is
            // every missing member's selection.
            let interleaved = if n_local == 0 { 0 } else { self.env.frames.len() };
            for i in (interleaved..self.env.frames.len()).rev() {
                self.frame_extensions(i, name, &mut out);
                if !out.is_empty() {
                    out.retain(|&s| self.is_given_accessible(s));
                    if !out.is_empty() {
                        break 'nearest;
                    }
                }
            }
            for i in (0..interleaved).rev() {
                self.frame_extensions(i, name, &mut out);
                if !out.is_empty() {
                    out.retain(|&s| self.is_given_accessible(s));
                    if !out.is_empty() {
                        break 'nearest;
                    }
                }
                while next < n_local && self.import_at(next).depth as usize > i {
                    let depth = self.import_at(next).depth;
                    let named;
                    (imports, named) = self.imports_extensions_at(next, n_local, depth, name, &mut out);
                    if !out.is_empty() {
                        // An import cannot shadow what an enclosing scope binds with a higher
                        // precedence, a definition or, over a wildcard, a named import, unless it
                        // is the same reference (`checkNewOrShadowed`): the reference is ambiguous
                        // and the lexical attempt fails.
                        if self.extension_defined_outside(i, name, &out) || (!named && self.named_import_outside(depth, name, &out)) {
                            out.clear();
                            imports = 0;
                        }
                        break 'nearest;
                    }
                    while next < n_local && self.import_at(next).depth == depth {
                        next += 1;
                    }
                }
            }
            // The file's own extensions of its package are definitions of the scope its imports
            // are in, which they beat; those of the package's other files come after the imports.
            let chain = self.pkg_chain();
            let file = self.env.file;
            // The file's package's, `out` being empty here, set apart only where there are any.
            self.pkg_extensions(chain[0], name, &mut out);
            let mut first = Vec::new();
            if !out.is_empty() {
                first = std::mem::take(&mut out);
                if first.iter().any(|&s| self.syms.sym(s).file == file) {
                    out.extend(first.iter().copied().filter(|&s| self.syms.sym(s).file == file && self.is_given_accessible(s)));
                    if !out.is_empty() {
                        break 'nearest;
                    }
                }
            }
            let n_imports = self.import_count();
            if n_imports > n_local {
                imports = self.imports_extensions_at(n_local, n_imports, 0, name, &mut out).0;
                if !out.is_empty() {
                    break 'nearest;
                }
            }
            scala_read = chain[0] == scala_pkg;
            if !first.is_empty() {
                out.append(&mut first);
                out.retain(|&s| self.is_given_accessible(s));
                if !out.is_empty() {
                    break 'nearest;
                }
            }
            for k in 1..chain.len() {
                self.pkg_extensions(chain[k], name, &mut out);
                if !out.is_empty() {
                    out.retain(|&s| self.is_given_accessible(s));
                    if !out.is_empty() {
                        scala_read = chain[..=k].contains(&scala_pkg);
                        break 'nearest;
                    }
                }
            }
            // The chain holds `scala` (`pkg_chain`), read in full.
            scala_read = true;
            if let Some(predef) = self.loaded.as_ref().and_then(|l| l.predef) {
                self.module_extensions(predef, name, &mut out);
                out.retain(|&s| self.is_given_accessible(s));
            }
        }
        if !scala_read {
            self.add_scala_extensions(name, &mut out);
        }
        (out, imports)
    }

    /// Package `scala`'s extensions called `name` after the nearest scope's, apart.
    #[cold]
    #[inline(never)]
    fn add_scala_extensions(&mut self, name: Name, out: &mut Vec<SymId>) {
        let mut std = Vec::new();
        self.pkg_extensions(self.b.scala_pkg, name, &mut std);
        for s in std {
            if !out.contains(&s) && self.is_given_accessible(s) {
                out.push(s);
            }
        }
    }

    /// Whether a frame outside the frame `inner`, or the file's own package, defines an extension
    /// method called `name` other than those of `found`.
    #[cold]
    fn extension_defined_outside(&mut self, inner: usize, name: Name, found: &[SymId]) -> bool {
        let mut outer = Vec::new();
        for j in (0..inner).rev() {
            self.frame_extensions(j, name, &mut outer);
            if outer.iter().any(|&s| !found.contains(&s) && self.is_given_accessible(s)) {
                return true;
            }
        }
        let chain = self.pkg_chain();
        let file = self.env.file;
        self.pkg_extensions(chain[0], name, &mut outer);
        outer.iter().any(|&s| self.syms.sym(s).file == file && !found.contains(&s) && self.is_given_accessible(s))
    }

    /// Whether the nearest named import of a scope outside the one at `depth`, the file's among
    /// them, that brings an extension method called `name` brings another than those of `found`.
    /// One further out is shadowed by that one, a binding of the same precedence nearer
    /// (`isPossibleImport`).
    #[cold]
    fn named_import_outside(&mut self, depth: u32, name: Name, found: &[SymId]) -> bool {
        let mut outer = Vec::new();
        for k in 0..self.import_count() {
            let imp = self.import_at(k);
            if imp.depth >= depth || imp.name != Some(name) {
                continue;
            }
            outer.clear();
            self.import_extensions(imp, name, &mut outer);
            outer.retain(|&s| self.is_given_accessible(s));
            if !outer.is_empty() {
                return outer.iter().any(|s| !found.contains(s));
            }
        }
        false
    }

    /// The extensions called `name` that the imports from position `from` up to `to` at depth
    /// `depth` bring, how many of them brought one, and whether those are named imports: the
    /// named imports' where one brings one, which beat the wildcards of their scope
    /// (`checkImportAlternatives`).
    fn imports_extensions_at(&mut self, from: usize, to: usize, depth: u32, name: Name, out: &mut Vec<SymId>) -> (u32, bool) {
        let mut imports = 0;
        let mut named = false;
        for k in from..to {
            let imp = self.import_at(k);
            if imp.depth != depth {
                break;
            }
            if self.import_hides(imp, name) || (named && imp.name.is_none()) {
                continue;
            }
            let before = out.len();
            self.import_extensions(imp, name, out);
            let mut j = before;
            while j < out.len() {
                if self.is_given_accessible(out[j]) {
                    j += 1;
                } else {
                    out.remove(j);
                }
            }
            if out.len() > before {
                if imp.name.is_some() && !named {
                    // A scope lists its named imports first: what came before was named too.
                    named = true;
                }
                imports += 1;
            }
        }
        (imports, named)
    }

    /// The extension methods called `name` that the import `imp` brings.
    #[inline]
    fn import_extensions(&mut self, imp: ResolvedImport, name: Name, out: &mut Vec<SymId>) {
        match (imp.target, imp.name) {
            (ImportTarget::PkgMember(p, orig), Some(n)) if n == name => self.pkg_extensions(p, orig, out),
            (ImportTarget::PkgAll(p), None) => self.pkg_extensions(p, name, out),
            (ImportTarget::ClassMember(c, orig), Some(n)) if n == name => self.module_extensions(c, orig, out),
            (ImportTarget::ClassAll(c), None) => self.module_extensions(c, name, out),
            (ImportTarget::ValueAll(v), None) => self.value_extensions(v, name, out),
            (ImportTarget::ValueMember(v, orig), Some(n)) if n == name => self.value_extensions(v, orig, out),
            _ => {}
        }
    }

    /// dotty's `findRef` for an extension method with its `altImports` (Typer.scala 213, 291 to
    /// 330, `checkImportAlternatives`): the extensions called `name` that the innermost import
    /// bringing one brings, and those of every other import of its scope that brings one, each
    /// import's an alternative of its own (the overloads of one object, an extension two objects
    /// inherit from one trait two references): a named import's in the place of the wildcards',
    /// the wildcards' beside each other. Fewer than two where no two imports of that scope bring
    /// the name.
    pub(super) fn import_alternatives(&mut self, name: Name) -> Vec<ImportAlternative> {
        let mut groups: Vec<ImportAlternative> = Vec::new();
        let mut first: Option<(u32, bool)> = None;
        for i in 0..self.import_count() {
            let imp = self.import_at(i);
            if first.is_some_and(|(depth, _)| depth != imp.depth) {
                break;
            }
            if self.import_hides(imp, name) {
                continue;
            }
            let mut syms = Vec::new();
            self.import_extensions(imp, name, &mut syms);
            syms.retain(|&s| self.is_given_accessible(s));
            if syms.is_empty() {
                continue;
            }
            // The object the import reaches, through a value that is it (`val alias: A.type = A`):
            // two imports of one object are one reference, as `addAltImport`'s `isSameRef` has it.
            let module = match imp.target {
                ImportTarget::ClassAll(c) | ImportTarget::ClassMember(c, _) => Some(c),
                ImportTarget::ValueAll(v) | ImportTarget::ValueMember(v, _) => {
                    self.import_value_class(v).filter(|&c| self.syms.class(c).kind == ClassKind::Object)
                }
                _ => None,
            };
            let found = ImportAlternative { module, syms };
            let named = imp.name.is_some();
            match first {
                Some((_, true)) if !named => {}
                Some((depth, false)) if named => {
                    groups.clear();
                    groups.push(found);
                    first = Some((depth, true));
                }
                Some(_) if groups.contains(&found) => {}
                Some(_) => groups.push(found),
                None => {
                    first = Some((imp.depth, named));
                    groups.push(found);
                }
            }
        }
        groups
    }

    // ---- type expressions ----
    pub fn class_arity(&self, c: ClassId) -> usize {
        if let Some(info) = self.syms.class_done(c) {
            return info.tparams.len();
        }
        let info = self.syms.class(c);
        if info.def.is_none() {
            return info.tparams.len();
        }
        let def = self.ast(info.file).def(info.def.unwrap());
        match &def.kind {
            DefKind::Class(cls) => {
                if cls.kind == ast::ClassKind::EnumCase {
                    if let Owner::Class(companion) = info.owner {
                        let e = self.syms.class(companion).companion;
                        if let Some(copied) = e.and_then(|e| self.copied_enum_tparams(cls, e)) {
                            return copied.len();
                        }
                    }
                }
                cls.tparams.len()
            }
            DefKind::Given(g) => g.tparams.len(),
            DefKind::TypeAlias { tparams, .. } => tparams.len(),
            _ => 0,
        }
    }

    /// What an alias whose right-hand side is a match type is used as: its application by
    /// name, as a lambda over its parameters when it has any.
    pub(super) fn match_alias_ctor(&mut self, a: AliasId) -> TypeId {
        // Read through the completion's boundary (`complete_alias`: a demand, a suspension, a
        // wait for another worker's completion), but for the alias this worker is completing,
        // whose own cases name it.
        if !(self.syms.alias(a).state() == Completion::InProgress && self.syms.alias(a).state().mine()) {
            self.complete_alias(a);
        }
        let tparams = self.syms.aliases[a.idx()].tparams.clone();
        if tparams.is_empty() {
            return self.types.mk(Type::Alias(a, EMPTY_LIST));
        }
        let ps: Vec<TypeId> = tparams.iter().map(|&p| self.types.param(p)).collect();
        let l = self.types.list(&ps);
        let body = self.types.mk(Type::Alias(a, l));
        self.types.mk(Type::Lambda(l, body))
    }

    /// An alias's right-hand side was resolved where the alias is declared; inside an inline
    /// expansion the type parameters it names are the expansion's (`type Typeclass[T] =
    /// TypeClass[T]` of a `Common[TypeClass[_]]`, expanded for a `Common[TC]`).
    fn in_expansion(&mut self, t: TypeId) -> TypeId {
        if self.inline.tparams.is_empty() || self.completing > 0 || t == ERROR {
            t
        } else {
            self.subst_inline_tparams(t)
        }
    }

    pub(super) fn type_ref_to_type(&mut self, r: TypeRef, span: Span, applied: bool) -> TypeId {
        match r {
            TypeRef::Param(p) => match self.inline_tparam(p) {
                Some(t) => t,
                None => {
                    self.types.param(p)
                }
            },
            TypeRef::Class(c) => {
                if self.class_arity(c) == 0 {
                    self.types.class(c, &[])
                } else {
                    let _ = (span, applied);
                    self.ctor_of(c)
                }
            }
            TypeRef::Alias(a) => {
                if self.is_match_alias(a) {
                    return self.match_alias_ctor(a);
                }
                self.complete_alias(a);
                if self.syms.aliases[a.idx()].declared_rhs != crate::tir::NO_TYPE {
                    self.declared_lost = true;
                    self.declared_alias_hit = Some(a);
                }
                let info = &self.syms.aliases[a.idx()];
                if info.is_abstract() {
                    return self.types.mk(Type::Decl(a));
                }
                if self.alias_by_name(a) {
                    return self.match_alias_ctor(a);
                }
                // An alias of a union is its union named, which an inferred type does not widen,
                // as dotty's `widen` does not dealias the alias's `TypeRef`: `val x = 1:
                // MonthNumber` is a `MonthNumber` (pos/22219).
                if self.union_alias(a) && self.private_alias_prefix.is_none() {
                    if let Type::Union(x, y, _) = self.types.get(self.syms.aliases[a.idx()].rhs) {
                        let named = self.types.union_as(UnionKind::Named, x, y);
                        let named = self.in_expansion(named);
                        return self.retain_alias(named, a);
                    }
                }
                // A private alias named where a companion's `apply` is seen from a receiver is the
                // receiver's member of the name (`companion_apply_sig`).
                if let Some((k, prefix)) = self.private_alias_prefix {
                    if self.syms.aliases[a.idx()].owner == Owner::Class(k) && self.private_alias(a) {
                        let name = self.syms.aliases[a.idx()].name;
                        return self.types.mk(Type::Member(prefix, name));
                    }
                }
                // The alias named is dotty's `TypeRef`, whose top carries no annotation of its right
                // side: `hasAnnotation` reads a type after `stripTypeVar`, never dealiased (Types.scala
                // 438-440), so `type Checked = Option[Int] @RuntimeChecked` exempts nothing it names.
                let info = &self.syms.aliases[a.idx()];
                let rhs = self.types.unannotated(info.rhs);
                let parameterized = !(info.tparams.is_empty() || info.rhs == ERROR);
                let t = if !parameterized {
                    rhs
                } else {
                    let tparams = info.tparams.clone();
                    let ps: Vec<TypeId> = tparams.iter().map(|&p| self.types.param(p)).collect();
                    let l = self.types.list(&ps);
                    self.types.mk(Type::Lambda(l, rhs))
                };
                let t = self.in_expansion(t);
                if parameterized {
                    // Applied, the alias is retained with its arguments where `TyExpr::Apply` applies it.
                    if self.semantic {
                        self.semantic_alias_ctor = Some(a);
                    }
                    t
                } else {
                    self.retain_alias(t, a)
                }
            }
            TypeRef::Member(c, name) => {
                let prefix = match self.inline_this_of(c) {
                    Some(t) => t,
                    None => self.this_prefix(c),
                };
                // A member of the self type is kept by name through `c.this`: an alias of it
                // holds only on a receiver that is the self type, which `c.this` is and a
                // `bus: C` outside the trait is not.
                if self.syms.class(c).declared_self.is_some() && matches!(self.types.get(prefix), Type::This(k) if k == c) && !self.has_type_member(c, name) && self.self_type_member_class(c, name).is_some() {
                    return self.types.mk(Type::Member(prefix, name));
                }
                let t = self.member_type(prefix, name).unwrap_or(ERROR);
                self.in_expansion(t)
            }
            TypeRef::ValueMember(v, name) => {
                let prefix = self.import_value_type(v);
                match self.member_type(prefix, name) {
                    Some(t) => t,
                    None => match self.nested_class_through(prefix, name) {
                        Some(c) => self.type_ref_to_type(TypeRef::Class(c), span, applied),
                        None => ERROR,
                    },
                }
            }
        }
    }

    /// `t`, the expansion of a reference to the alias `a`, with the reference retained over it where the typer
    /// types for teq fix's SemanticDB forms (`Worker::semantic`): dotty's `TypeRef` of the alias, which its
    /// `widen` and its signatures keep (TypeOps.scala 264-267 at 3.8.4).
    fn retain_alias(&mut self, t: TypeId, a: AliasId) -> TypeId {
        if !self.semantic || t == ERROR {
            return t;
        }
        self.types.retained(t, Retention::Alias(a, EMPTY_LIST))
    }

    /// The term member `name` of the value an import opens: named, through its wildcard (no
    /// given) or its given selector (only givens).
    #[cold]
    #[inline(never)]
    fn value_import_term(&mut self, imp: ResolvedImport, name: Name) -> Option<TermRef> {
        match imp.target {
            ImportTarget::ValueMember(v, orig) if imp.name == Some(name) => {
                let ty = self.import_value_ret(v);
                // A member the import cannot reach is none it brings, named or not.
                let Some((m, _)) = self.find_member(ty, orig) else {
                    if let Some(r) = self.value_class_term(v, orig) {
                        return Some(r);
                    }
                    if let Some(r) = self.value_export_term(ty, orig) {
                        return Some(r);
                    }
                    return if self.extension_call_head { self.value_extension_term(v, orig) } else { None };
                };
                self.is_accessible(m).then_some(TermRef::ValueMember(v, m))
            }
            ImportTarget::ValueAll(v) if imp.name.is_none() => {
                let ty = self.import_value_ret(v);
                let ty = self.zonk(ty);
                if matches!(self.types.get(ty), Type::Var(_)) || self.import_hides(imp, name) {
                    return None;
                }
                let Some((m, _)) = self.find_member(ty, name) else {
                    if let Some(r) = self.value_class_term(v, name) {
                        return Some(r);
                    }
                    if let Some(r) = self.value_export_term(ty, name).filter(|&r| !self.is_given_ref(r)) {
                        return Some(r);
                    }
                    return if self.extension_call_head { self.value_extension_term(v, name) } else { None };
                };
                (!self.syms.is_given(m) && self.is_accessible(m)).then_some(TermRef::ValueMember(v, m))
            }
            ImportTarget::ValueGivens(v) => {
                let ty = self.import_value_ret(v);
                let ty = self.zonk(ty);
                let (m, _) = self.find_member(ty, name)?;
                (self.syms.is_given(m) && self.is_accessible(m)).then_some(TermRef::ValueMember(v, m))
            }
            _ => None,
        }
    }

    /// The class `name` nested in the class of the value an import opens, where no term of the
    /// name is a member: its constructor proxy (`NamerOps.addConstructorProxies`) or a case class's
    /// synthetic companion, a member of that class read on the value; a proxy the lookup passes
    /// (`skip_proxy`) is none.
    fn value_class_term(&mut self, v: ValueImport, name: Name) -> Option<TermRef> {
        let prefix = self.import_value_probe(v);
        let c = self.nested_class_through(prefix, name).filter(|&c| self.needs_constructor_proxy(c) && !self.skip_proxy(c))?;
        Some(TermRef::ValueClass(v, c))
    }

    /// Whether the term a class nested in an imported value's class is named by is a constructor
    /// proxy (a plain class's; a case class's companion is a real one) that the lookup passes.
    pub(super) fn skip_proxy(&self, c: ClassId) -> bool {
        self.skip_proxies && self.is_constructor_proxy(c)
    }

    /// The binding a constructor proxy found for `name` shadows, which a name outside an
    /// application stands for instead (dotty's `Typer.checkNotShadowed`, through `findRef`
    /// excluding `PhantomSymbol`): none of the empty package's, a class or an object there; a
    /// top-level `def` or `val` is its file's `$package` object's member in dotty.
    #[cold]
    #[inline(never)]
    fn shadowed_by_proxy(&mut self, name: Name) -> Option<TermRef> {
        let outer = std::mem::replace(&mut self.skip_proxies, true);
        let found = self.lookup::<TermRef>(name, None);
        self.skip_proxies = outer;
        let owner = match found? {
            TermRef::Class(c) => self.syms.class(c).owner,
            TermRef::Package(_) | TermRef::SelfAlias(_) | TermRef::ValueClass(..) => return found,
            other => {
                let s = other.sym()?;
                // A binding the use cannot access (a private member a wildcard import brings) is
                // none it shadows: dotty's `findRef` keeps the accessible denotations alone.
                let accessible = match self.syms.alternatives(s) {
                    Some(alts) => alts.to_vec().into_iter().any(|a| self.binding_accessible(other, a)),
                    None => self.binding_accessible(other, s),
                };
                if !accessible {
                    return None;
                }
                let info = self.syms.sym(s);
                if !matches!(info.kind, SymKind::Object(_)) {
                    return found;
                }
                info.owner
            }
        };
        (owner != Owner::Package(ROOT_PKG)).then_some(found?)
    }

    /// Whether the member `s` a found binding `r` names is accessible where the lookup stands: its
    /// private and qualified access, and a protected one's through the receiver the binding
    /// selects it on (an imported object or value; `this` reaches it), as `isAccessibleFrom`.
    fn binding_accessible(&mut self, r: TermRef, s: SymId) -> bool {
        if !self.is_accessible(s) {
            return false;
        }
        if self.syms.sym(s).mods & mods::PROTECTED == 0 {
            return true;
        }
        let recv_ty = match r {
            TermRef::ModuleMember(c, _) => self.types.class(c, &[]),
            TermRef::ValueMember(v, _) => self.import_value_ret(v),
            _ => return true,
        };
        self.protected_denied(s, false, recv_ty).is_none()
    }

    /// What the class of an imported value exports under `name`, its own clauses' and its
    /// parents': an export forwarder is a member of the class (dotty's `Namer.addForwarders`), so an
    /// import of the value brings it as a selection of the value reaches it. The export's target is
    /// an object's or a package's member, which needs no value.
    fn value_export_term(&mut self, ty: TypeId, name: Name) -> Option<TermRef> {
        let c = self.class_of(ty)?;
        self.exports_of(c).and_then(|e| e.terms.get(&name).copied())
    }

    /// The type member `name` of the value an import opens, named or through its wildcard.
    #[cold]
    #[inline(never)]
    fn value_import_type(&mut self, imp: ResolvedImport, name: Name) -> Option<TypeRef> {
        let (v, member) = match imp.target {
            ImportTarget::ValueMember(v, orig) if imp.name == Some(name) => (v, orig),
            ImportTarget::ValueAll(v) if imp.name.is_none() && !self.import_hides(imp, name) => (v, name),
            _ => return None,
        };
        if self.value_has_type(v, member) {
            return Some(TypeRef::ValueMember(v, member));
        }
        // A type the value's class exports, as an export of a term comes (`value_export_term`).
        let ty = self.import_value_ret(v);
        let c = self.class_of(ty)?;
        self.exports_of(c).and_then(|e| e.types.get(&member).copied())
    }

    /// What a lookup through the value an import opens asks for the members it has: the value's
    /// path, or for a val an object inherits its declared type, as `value_import_term` reads the
    /// terms. A member's existence does not depend on the object, and the object is not
    /// completed for it: a name of the object's own parents may be looked up through the import
    /// while they are resolved (`import throwables.syntax.*` beside `object throwables extends
    /// Wrapper[Throwable]`). The member found is read through the object (`import_value_type`).
    fn import_value_probe(&mut self, v: ValueImport) -> TypeId {
        let (_, module, through) = self.import_values[v.0 as usize];
        match (through, module) {
            (None, Some(o)) if self.syms.class(o).kind == ClassKind::Object => self.import_value_ret(v),
            _ => self.import_value_prefix(v),
        }
    }

    /// The class nested in the class of the value an import opens, or in a base of it, named
    /// `name`.
    pub(super) fn value_nested_class(&mut self, v: ValueImport, name: Name) -> Option<ClassId> {
        let ty = self.import_value_ret(v);
        self.nested_class_through(ty, name)
    }

    /// Whether the value an import opens has the type member or nested class `name`.
    fn value_has_type(&mut self, v: ValueImport, name: Name) -> bool {
        let prefix = self.import_value_probe(v);
        let mark = self.snapshot();
        let found = self.member_type(prefix, name).is_some() || self.nested_class_through(prefix, name).is_some();
        self.rollback(&mark);
        found
    }

    pub(super) fn resolve_type_path(&mut self, id: TyExprId) -> Option<TermRef> {
        let ast = self.cur_ast();
        match ast.ty(id) {
            TyExpr::Name(n) => self.lookup_term(n),
            TyExpr::Select(q, n) => match self.resolve_type_path(q)? {
                TermRef::Package(p) => self.pkg_term(p, n),
                TermRef::Global(s) | TermRef::ModuleMember(_, s) | TermRef::This(_, s) | TermRef::ValueMember(_, s) => {
                    let c = self.forwarded_object(s)?;
                    self.module_term(c, n)
                }
                _ => None,
            },
            _ => None,
        }
    }

    /// The object a path's symbol names: the object, or an export's stable forwarder of one
    /// (`final def O: p.O.type`), a path to it as dotty's `StableRealizable` forwarder is, through
    /// the forwarders it relays.
    pub(super) fn forwarded_object(&mut self, s: SymId) -> Option<ClassId> {
        let mut s = s;
        for _ in 0..16 {
            match self.syms.sym(s).kind {
                SymKind::Object(c) => return Some(c),
                SymKind::Def if self.syms.sym(s).stable => match self.syms.forward_of(s) {
                    Some(fwd) => s = fwd.target,
                    // Another module's forwarder, read from its pickle: the object its result's
                    // singleton names.
                    None => {
                        let ret = self.sig_of(s).ret;
                        return match self.types.get(ret) {
                            Type::Term(m) => match self.syms.sym(m).kind {
                                SymKind::Object(c) => Some(c),
                                _ => None,
                            },
                            Type::Class(k, _) if self.syms.class(k).kind == ClassKind::Object => Some(k),
                            _ => None,
                        };
                    }
                },
                _ => return None,
            }
        }
        None
    }

    /// Whether the written type's head names an alias of the std's `scala.scalajs.js` package
    /// (`js.Function2`, `js.Array[Int]`), a JavaScript type a cast leaves untested, before the alias
    /// is expanded into scala's type, or an alias or an opaque type that stands for one, whatever
    /// path selects it (`shape.Values` of a value's class); a library body's cast the loader
    /// recorded so (`js_alias_types`). `JSCodeGen.genAsInstanceOf` reads the cast's type after
    /// erasure, which sees through all of them.
    pub(super) fn written_js_alias(&mut self, id: TyExprId) -> bool {
        let ast = self.cur_ast();
        if ast.js_alias_types.contains(&id) {
            return true;
        }
        let head = match ast.ty(id) {
            TyExpr::Apply(f, _) => f,
            _ => id,
        };
        let found = match ast.ty(head) {
            TyExpr::Name(n) => self.lookup_type(n),
            TyExpr::Select(q, n) => self.lookup_type_in_path(q, n).or_else(|| self.value_path_type(q, n)),
            _ => None,
        };
        match found {
            Some(TypeRef::Alias(a)) => self.alias_names_js(a),
            Some(TypeRef::Class(c)) => self.opaque_names_js(c),
            _ => false,
        }
    }

    /// Whether the class is an opaque type whose right side names a JavaScript type the std holds
    /// as an alias of a Scala one (`ClassInfo::underlying_js`).
    pub(crate) fn opaque_names_js(&mut self, c: ClassId) -> bool {
        if self.syms.class(c).kind != ClassKind::Opaque {
            return false;
        }
        // One this thread is completing (its right side naming itself) stays as it stands.
        let state = self.syms.class(c).state();
        if !(state.get() == Completion::InProgress && state.mine()) {
            self.complete_class(c);
        }
        self.syms.class(c).underlying_js
    }

    /// The type `n` of the class of the stable value the path `q` names (`shape.Values`), its
    /// inherited type members among them.
    fn value_path_type(&mut self, q: TyExprId, n: Name) -> Option<TypeRef> {
        let Some(Ok(p)) = self.type_path(q) else { return None };
        let under = self.widen_path(p);
        let c = self.types.named_class(under)?;
        self.member_type_of(c, n)
    }

    /// Whether the alias stands for a JavaScript type: one of the std's `scala.scalajs.js`
    /// package (`js.Array`), or one whose right side names such a type through any aliases
    /// (`type Values = js.Array[Int]`). A cast to it is one to a JS type, which
    /// `JSCodeGen.genAsInstanceOf` leaves untested by the type's symbol after dealiasing
    /// (`typeSymbol.isJSType`), where the std holds the type as an alias of a Scala one.
    pub(crate) fn alias_names_js(&mut self, a: AliasId) -> bool {
        let Some(js) = self.scalajs_pkg() else { return false };
        if matches!(self.syms.alias(a).owner, Owner::Package(p) if p == js) {
            return true;
        }
        // One this thread is completing (an alias naming itself) stays as it stands.
        let state = self.syms.alias(a).state();
        if !(state.get() == Completion::InProgress && state.mine()) {
            self.complete_alias(a);
        }
        self.syms.alias(a).js
    }

    /// The type `n` selected from the package or object that the path `q` names.
    pub fn lookup_type_in_path(&mut self, q: TyExprId, n: Name) -> Option<TypeRef> {
        match self.resolve_type_path(q)? {
            TermRef::Package(p) => self.pkg_type(p, n),
            TermRef::Global(s) | TermRef::ModuleMember(_, s) | TermRef::This(_, s) | TermRef::ValueMember(_, s) => {
                let c = self.forwarded_object(s)?;
                self.module_type(c, n)
            }
            _ => None,
        }
    }

    /// `p.T` for a path `p` that is a val or a parameter, `this.T` and `C.this.T`: the type
    /// member through the path. None where the path names a package or an object, whose
    /// members `lookup_type_in_path` finds.
    fn dependent_type(&mut self, q: TyExprId, n: Name, span: Span) -> Option<TypeId> {
        let ast = self.cur_ast();
        // In an inline expansion `this` and `C.this` are the receiver; inside a refinement `this`
        // is the refined type's self.
        let prefix = match ast.ty(q) {
            TyExpr::Name(names::THIS) if !self.refine_scopes.is_empty() => self.refinement_this(q)?,
            TyExpr::Name(names::THIS) => {
                let c = self.this_class()?;
                self.complete_class(c);
                self.inline_this_of(c).unwrap_or_else(|| self.this_prefix(c))
            }
            TyExpr::Select(k, names::THIS) => {
                let TyExpr::Name(class_name) = ast.ty(k) else { return None };
                let c = self.qualified_this_class(class_name)?;
                self.complete_class(c);
                self.inline_this_of(c).unwrap_or_else(|| self.this_prefix(c))
            }
            _ => match {
                let r = self.resolve_type_path(q);
                if r.map_or(false, |r| matches!(r, TermRef::Package(_)) || r.sym().is_some_and(|s| self.forwarded_object(s).is_some())) {
                    return None;
                }
                self.type_path(q)?
            } {
                Ok(p) => p,
                Err(s) => match self.def_prefix(q, s) {
                    Some(p) => p,
                    None => {
                    let ty = self.sig_of(s).ret;
                    let what = if self.syms.sym(s).kind == SymKind::Def { "=> " } else { "" };
                    let msg = format!(
                        "({} : {}{}) is not a valid type prefix, since it is not an immutable path",
                        self.name_str(self.syms.sym(s).name),
                        what,
                        self.show(ty)
                    );
                    self.error(ast.ty_spans[q.idx()], msg);
                    return Some(ERROR);
                    }
                },
            },
        };
        let outer_use = self.cycle_at_use.replace(false);
        let found = self.member_type(prefix, n);
        if std::mem::replace(&mut self.cycle_at_use, outer_use) == Some(true) {
            self.report_recursion_at_use(span, prefix, n);
            return Some(ERROR);
        }
        match found {
            Some(t) => {
                if self.deps.is_some() {
                    self.deps_member_alias(prefix, n);
                }
                Some(t)
            }
            None => match self.nested_class_through(prefix, n) {
                Some(c) => Some(self.type_ref_to_type(TypeRef::Class(c), span, false)),
                None => {
                    let hint = self.dynamic_hint(prefix);
                    let msg = format!("type {} is not a member of {}{}", self.name_str(n), self.show(prefix), hint);
                    self.error(span, msg);
                    Some(ERROR)
                }
            },
        }
    }

    pub fn resolve_type(&mut self, id: TyExprId) -> TypeId {
        let t = self.resolve_type_ctor(id);
        self.resolved_type_at(t, id)
    }

    /// The type a definition writes at `ty`, read from a node the parser read as a pattern's type: there a
    /// lowercase type argument is a type variable the pattern would bind (`TyExpr::TypeVar`); in a definition's
    /// type it is the type of that name, as the reference types a name outside `Mode.Pattern`. Each such node is
    /// resolved as the name it was written as and stands for that type while the whole is resolved.
    pub(super) fn resolve_definition_type(&mut self, ty: TyExprId) -> TypeId {
        let mut vars: Vec<(TyExprId, Name)> = Vec::new();
        self.pattern_type_vars(ty, &mut vars);
        let mark = self.case_binders.len();
        for (id, n) in vars {
            let span = self.cur_ast().ty_spans[id.idx()];
            let named = self.resolve_type_name(id, n, span);
            let t = self.resolved_type_at(named, id);
            self.case_binders.push((n, t));
        }
        let t = self.resolve_type(ty);
        self.case_binders.truncate(mark);
        t
    }

    /// The nodes of the type `ty` that the parser made a pattern's type variables: the lowercase arguments of
    /// its applications and tuples, at any depth (`Parser::unbind_type_variables`).
    fn pattern_type_vars(&self, ty: TyExprId, out: &mut Vec<(TyExprId, Name)>) {
        let ast = self.cur_ast();
        let (TyExpr::Apply(_, args) | TyExpr::Tuple(args)) = ast.ty(ty) else { return };
        for &a in ast.ty_list(args) {
            match ast.ty(a) {
                TyExpr::TypeVar(n) => out.push((a, n)),
                TyExpr::Apply(..) | TyExpr::Tuple(..) => self.pattern_type_vars(a, out),
                _ => {}
            }
        }
    }

    /// What `resolve_type` makes of the constructor-level type `t` resolved for the node `id`.
    fn resolved_type_at(&mut self, t: TypeId, id: TyExprId) -> TypeId {
        // `adaptType`'s `etaExpand` of a bare binder still under its completer.
        if !self.binder_completing.is_empty() && self.eta_read_at(t, id) {
            return ERROR;
        }
        if let Type::Ctor(c) = self.types.get(t) {
            // A bare generic class outside of a constructor position gets unknown arguments.
            let n = self.class_arity(c);
            let args = vec![ERROR; n];
            return self.applied_class(c, &args);
        }
        let t = self.normalize(t);
        self.seen_from_receiver_paths(t)
    }

    /// A declared type (a parameter's, a result's, a bound, an alias's right-hand side) as
    /// `resolve` resolves it, with its declared view (`MethodSig::declared`): what dotty's
    /// `TypeErasure` reads of the declaration, and its pickle states, that the type normalizes
    /// away, `NO_TYPE` where nothing is. The view is noted as the type expressions resolve
    /// (`note_declared`): a union of one type twice (`V | V`, `OrType`'s `erasedLub` of two
    /// `ErasedValueType`s), a `*:` chain spelled to the `EmptyTuple` alias (`tupleArity`), a
    /// reference to an alias that declares one, an array of such a type. The views noted are kept
    /// until the outermost declared type is resolved, keyed by their type expressions: an alias
    /// completed inside another's resolution notes its own.
    pub(super) fn declared_view(&mut self, id: TyExprId, resolve: impl FnOnce(&mut Self) -> TypeId) -> (TypeId, TypeId) {
        let file = self.env.file;
        self.declaring += 1;
        let t = resolve(self);
        self.declaring -= 1;
        if self.declared_views.is_empty() {
            return (t, crate::tir::NO_TYPE);
        }
        let view = self.declared_views.get(&(file, id)).copied().unwrap_or(crate::tir::NO_TYPE);
        if self.declaring == 0 {
            self.declared_views.clear();
        }
        (t, view)
    }

    /// The type a signature declares where its declared view is a `*:` chain behind an alias (or
    /// an array of one): the chain, as a chain written in place is (`spelled_cons`), so that a body
    /// selecting a tuple member casts it to the tuple class as dotty's `trySmallGenericTuple`
    /// does; `t` elsewhere.
    pub(super) fn declared_chain(&self, t: TypeId, declared: TypeId) -> TypeId {
        if declared == crate::tir::NO_TYPE {
            return t;
        }
        // An abstract member stays itself; its view is its bound's, for the erasure.
        if matches!(self.types.get(declared), Type::Alias(a, _) if self.syms.aliases[a.idx()].is_abstract()) {
            return t;
        }
        let x = crate::symbols::expand_declared(&self.syms, &self.types, declared);
        let chain = |t: TypeId| matches!(self.types.get(t), Type::Class(c, _) if Some(c) == self.b.cons_tuple);
        match self.types.get(x) {
            _ if chain(x) => x,
            Type::Class(c, args) if c == self.b.array && self.types.items(args).first().is_some_and(|&e| chain(e)) => x,
            _ => t,
        }
    }

    fn note_declared(&mut self, id: TyExprId, view: TypeId) {
        let file = self.env.file;
        self.declared_views.insert((file, id), view);
    }

    fn declared_of(&self, id: TyExprId) -> Option<TypeId> {
        if self.declared_views.is_empty() {
            return None;
        }
        self.declared_views.get(&(self.env.file, id)).copied()
    }

    /// A reference to an alias that declares a view of its right-hand side: the alias, unapplied.
    fn note_declared_alias(&mut self, id: TyExprId, r: TypeRef) {
        if let TypeRef::Alias(a) = r {
            if self.syms.aliases[a.idx()].declared_rhs != crate::tir::NO_TYPE {
                let view = self.types.mk(Type::Alias(a, EMPTY_LIST));
                self.note_declared(id, view);
            }
        }
    }

    /// A union whose operands are one type, or declare views: the union as written, operands kept.
    fn note_declared_union(&mut self, id: TyExprId, (a, x): (TyExprId, TypeId), (b, y): (TyExprId, TypeId)) {
        if !self.same_type(x, y) && self.declared_views.is_empty() {
            return;
        }
        let (va, vb) = (self.declared_of(a), self.declared_of(b));
        if self.same_type(x, y) || va.is_some() || vb.is_some() {
            let view = self.types.mk(Type::Union(va.unwrap_or(x), vb.unwrap_or(y), UnionKind::Hard));
            self.note_declared(id, view);
        }
    }

    /// A wrapper (`=> T`, `T @unchecked`) of a type that declares a view: the view.
    fn note_declared_through(&mut self, id: TyExprId, inner: TyExprId) {
        if let Some(view) = self.declared_of(inner) {
            self.note_declared(id, view);
        }
    }

    /// An intersection with an operand that declares a view: the intersection as written, raw
    /// (`(V | V) & Any`, which the store makes `V`).
    fn note_declared_inter(&mut self, id: TyExprId, (a, x): (TyExprId, TypeId), (b, y): (TyExprId, TypeId)) {
        let (va, vb) = (self.declared_of(a), self.declared_of(b));
        if va.is_some() || vb.is_some() {
            let view = self.types.mk(Type::Inter(va.unwrap_or(x), vb.unwrap_or(y)));
            self.note_declared(id, view);
        }
    }

    /// A refinement of a parent that declares a view: the refinement over the parent's view
    /// (`G[Int] { type T = Int }`, whose erasure is its parent's).
    fn note_declared_refined(&mut self, id: TyExprId, parent: TyExprId, t: TypeId) {
        let Some(view) = self.declared_of(parent) else { return };
        let mut chain = Vec::new();
        let mut at = t;
        while let Type::Refined(p, r) = self.types.get(at) {
            chain.push(r);
            at = p;
        }
        if chain.is_empty() {
            return;
        }
        let mut out = view;
        for &r in chain.iter().rev() {
            out = self.types.mk(Type::Refined(out, r));
        }
        self.note_declared(id, out);
    }

    /// An alias that declares a view applied to arguments, the alias with the arguments' views;
    /// an array of an element that declares one, the array of it.
    fn note_declared_application(&mut self, id: TyExprId, f: TyExprId, ctor: TypeId, args: &[TyExprId], resolved: &[TypeId]) {
        // Nothing noted yet: neither the constructor nor an argument declares a view.
        if self.declared_views.is_empty() {
            return;
        }
        let views: Vec<Option<TypeId>> = args.iter().map(|&a| self.declared_of(a)).collect();
        let items: Vec<TypeId> = views.iter().zip(resolved).map(|(v, &r)| v.unwrap_or(r)).collect();
        match self.declared_of(f).map(|v| self.types.get(v)) {
            Some(Type::Alias(a, _)) => {
                let l = self.types.list(&items);
                let view = self.types.mk(Type::Alias(a, l));
                self.note_declared(id, view);
            }
            _ if views.iter().any(Option::is_some) && matches!(self.types.get(ctor), Type::Ctor(c) if c == self.b.array) => {
                let view = self.applied_class(self.b.array, &items);
                self.note_declared(id, view);
            }
            _ => {}
        }
    }

    /// A type a signature declares (a result's, a value's): as `resolve_type` gives it, but
    /// for a cons tuple whose tail is written as a name of the empty tuple
    /// (`Int *: String *: EmptyTuple`), which stays the `*:` chain it is spelled as, as a
    /// library's signature does when read, where elsewhere it is the tuple class of its
    /// elements. scalac erases such a chain to `Product` and pickles it as written.
    pub fn resolve_declared_type(&mut self, id: TyExprId) -> TypeId {
        let t = self.resolve_type(id);
        self.spelled_cons(id, t).unwrap_or(t)
    }

    /// The `*:` chain `id` spells where `t`, its resolved type, is the tuple class of the chain's
    /// heads alone, an `Array` of one included. A chain behind an alias, a selection, a second
    /// alias or a substitution, which scalac also erases as the chain (`TypeErasure.tupleArity`),
    /// is resolved to the tuple class with its spelling gone: the declared view a type would need
    /// for it is E1's.
    pub(super) fn spelled_cons(&mut self, id: TyExprId, t: TypeId) -> Option<TypeId> {
        let ast = self.cur_ast();
        let Type::Class(c, targs) = self.types.get(t) else { return None };
        if c == self.b.array {
            let TyExpr::Apply(_, args) = ast.ty(id) else { return None };
            let (&[elem_expr], &[elem]) = (ast.ty_list(args), self.types.items(targs)) else { return None };
            let spelled = self.spelled_cons(elem_expr, elem)?;
            return Some(self.types.class(c, &[spelled]));
        }
        let TyExpr::Apply(..) = ast.ty(id) else { return None };
        let heads = chain_heads(ast, id)?;
        let elems = self.types.items(targs).to_vec();
        if !self.is_tuple_class(c) || elems.len() != heads {
            return None;
        }
        let (cons, empty) = (self.b.cons_tuple?, self.b.empty_tuple?);
        let mut chain = self.types.class(empty, &[]);
        for &e in elems.iter().rev() {
            chain = self.applied_class(cons, &[e, chain]);
        }
        Some(chain)
    }

    /// Like `resolve_type` but leaves an unapplied generic class as a type constructor.
    /// The operator `f` of an infix type, checked as `Typer.typedInfixOp` does by whatever it names: a
    /// class, an alias or an abstract type member, a type parameter.
    #[cold]
    #[inline(never)]
    fn infix_type_written(&mut self, f: TyExprId) {
        use super::infix::Infixed;
        let ast = self.cur_ast();
        let TyExpr::Name(n) = ast.ty(f) else { return };
        // What the name resolves to with the package it reaches it through (`TypeReach`, by `lookup`'s own
        // precedence; no span, as the type's own lookup reported what it had to).
        let reach = self.lookup::<TypeReach>(n, None);
        let of = match reach.map(|r| r.r) {
            // A std class at `scala` that stands for a scala-library class of another package (`STD_BINDINGS`) is,
            // reached at `scala` or through `Predef`, scala-library's alias of it, owned by a Scala 2 object.
            Some(TypeRef::Class(c)) if self.std_alias_at_scala(c) && reach.is_some_and(|r| r.pkg.is_none_or(|p| p == self.b.scala_pkg)) => Infixed::StdAlias,
            Some(TypeRef::Class(c)) => Infixed::Class(c),
            Some(TypeRef::Alias(a)) => Infixed::Alias(a),
            Some(TypeRef::Param(_)) => Infixed::TypeParam,
            // A member the class or one of its bases declares.
            Some(TypeRef::Member(c, m)) => match self.typer_type_member(c, m) {
                Some(a) => Infixed::Alias(a),
                None => match self.inherited_inner_class(c, m) {
                    Some(k) => Infixed::Class(k),
                    None => return,
                },
            },
            Some(TypeRef::ValueMember(v, m)) => match self.value_nested_class(v, m) {
                Some(k) => Infixed::Class(k),
                None => return,
            },
            None => return,
        };
        self.check_infix_type(f, n, of);
    }

    /// Whether `c` is a std class at package `scala` standing for a scala-library class of another package, which
    /// a name at `scala` reaches as scala-library's alias of it (`scala.Map` of `Predef`, `scala.Either`).
    fn std_alias_at_scala(&self, c: ClassId) -> bool {
        let info = self.syms.class(c);
        info.owner == Owner::Package(self.b.scala_pkg)
            && self.source(info.file).is_std
            && super::loader::compile::STD_BINDINGS.iter().any(|&(_, n, to)| to == "scala" && n == self.interner.get(info.name))
    }

    /// Whether the type a name resolved to is marked `@deprecated` and the name stands in a
    /// program's file: the name's own target decides that it is checked, where no deprecated
    /// definition was met before it (`deprecation::possible`), and turns the checks on.
    #[inline]
    fn names_deprecated_type(&self, r: TypeRef) -> bool {
        let marked = match r {
            TypeRef::Class(c) => self.syms.class(c).mods & crate::ast::mods::DEPRECATED != 0,
            TypeRef::Alias(a) => self.syms.alias(a).deprecated,
            _ => false,
        };
        marked && self.program_names_deprecated()
    }

    /// The type a name written at the node `id` stands for: a refinement's member, what the scope finds
    /// (its uses, index and dependency records made), a compiler-defined name, or the error of a name not found.
    fn resolve_type_name(&mut self, id: TyExprId, n: Name, span: Span) -> TypeId {
        if !self.refine_scopes.is_empty() {
            if let Some(t) = self.refinement_member(n, span) {
                return t;
            }
        }
        if let Some(r) = self.lookup_type_at(n, span) {
            if self.index.is_some() {
                self.index_type(id, r);
            }
            if super::deprecation::possible() || self.names_deprecated_type(r) {
                match r {
                    TypeRef::Class(c) => self.check_deprecated_class(c, span),
                    TypeRef::Alias(a) => self.check_deprecated_alias(a, span),
                    _ => {}
                }
            }
            match r {
                TypeRef::Class(c) => self.use_class(c, span),
                TypeRef::Alias(a) => self.use_alias(a, span),
                _ => {}
            }
            if self.deps.is_some() {
                self.deps_type_ref(r);
                if n == names::ANY_REF {
                    self.deps_written_name("AnyRef");
                }
            }
            let t = self.type_ref_to_type(r, span, false);
            if self.declaring > 0 && matches!(r, TypeRef::Alias(_)) {
                self.note_declared_alias(id, r);
            }
            if PROVING.get() && matches!(r, TypeRef::Class(_) | TypeRef::Param(_)) {
                self.prove_node(id, span);
            }
            return t;
        }
        match n {
            names::ANY => ANY,
            // The compiler-defined `Matchable` stands as `Any` here, as the loader reads a
            // jar's: every value but an `Any` is one.
            names::MATCHABLE => ANY,
            names::NOTHING => NOTHING,
            _ => {
                // the reference's MissingIdent, its plain branch (a member of a prefix below is scalac's E008)
                let msg = format!("Not found: type {}", self.name_str(n));
                self.not_found_error(n, span, msg, Some(crate::source::MissingKind::Type));
                ERROR
            }
        }
            
    }

    pub fn resolve_type_ctor(&mut self, id: TyExprId) -> TypeId {
        let ast = self.cur_ast();
        let span = ast.ty_spans[id.idx()];
        if PROVING.get() && matches!(ast.ty(id), TyExpr::Apply(..) | TyExpr::Fun(..) | TyExpr::Tuple(_) | TyExpr::Union(..) | TyExpr::Inter(..) | TyExpr::ByName(_) | TyExpr::Repeated(_)) {
            self.prove_node(id, span);
        }
        match ast.ty(id) {
            TyExpr::Name(n) => self.resolve_type_name(id, n, span),
            TyExpr::Select(q, n) => {
                if let Some(t) = self.dependent_type(q, n, span) {
                    // `C.this.T` in an inline body is the receiver's `T`, as a library body's
                    // resolved types are.
                    return self.seen_from_receiver_paths(t);
                }
                let found = self.lookup_type_in_path(q, n);
                if let Some(TypeRef::Class(c)) = found {
                    if self.syms.class(c).mods & mods::PRIVATE != 0 {
                        if let Some(TermRef::Package(p)) = self.resolve_type_path(q) {
                            if let Some(msg) = self.package_member_denied(p, TermRef::Class(c)) {
                                self.error(span, msg);
                            }
                        }
                    }
                }
                if let (Some(r), true) = (found, self.index.is_some()) {
                    self.index_type(id, r);
                }
                if super::deprecation::possible() || found.is_some_and(|r| self.names_deprecated_type(r)) {
                    match found {
                        Some(TypeRef::Class(c)) => self.check_deprecated_class(c, span),
                        Some(TypeRef::Alias(a)) => self.check_deprecated_alias(a, span),
                        _ => {}
                    }
                }
                match found {
                    Some(TypeRef::Class(c)) => self.use_class(c, span),
                    Some(TypeRef::Alias(a)) => self.use_alias(a, span),
                    _ => {}
                }
                if let (Some(r), true) = (found, self.deps.is_some()) {
                    self.deps_type_ref(r);
                    self.deps_type_path(q);
                    self.deps_export_path(q, n);
                }
                match found {
                    // `A.T` of an opaque type whose definition is visible here, written through a
                    // path whose root is no enclosing `this`: dotty's external reference, opaque
                    // for the implicit scope (`TypeRef(TermRef(A), T)`).
                    Some(r @ TypeRef::Class(c)) if self.transparent.contains(&c) && !self.types.is_path_class(c) => {
                        let t = self.type_ref_to_type(r, span, false);
                        if self.type_path_root_external(q, 0) { self.mark_external_opaques(t, &[c], 0) } else { t }
                    }
                    Some(r) => {
                        let t = self.type_ref_to_type(r, span, false);
                        if self.declaring > 0 && matches!(r, TypeRef::Alias(_)) {
                            self.note_declared_alias(id, r);
                        }
                        if PROVING.get() && matches!(r, TypeRef::Class(_)) {
                            self.prove_node(id, span);
                        }
                        t
                    }
                    // `scala.Any` from a package whose own `Any` shadows it (`scala.scalajs.js`).
                    None if matches!(n, names::ANY | names::NOTHING)
                        && matches!(self.resolve_type_path(q), Some(TermRef::Package(p)) if p == self.b.scala_pkg) =>
                    {
                        if n == names::ANY { ANY } else { NOTHING }
                    }
                    None => {
                        let msg = format!("type {} not found", self.name_str(n));
                        self.error(span, msg);
                        ERROR
                    }
                }
            }
            TyExpr::Apply(f, args) => {
                let mut operands = None;
                if matches!(ast.ty(f), TyExpr::Name(names::CONS_TUPLE)) && args.len == 2 {
                    match self.tuple_cons_type(args) {
                        Ok(t) => {
                            if self.declaring > 0 {
                                if let Some(chain) = self.spelled_cons(id, t) {
                                    self.note_declared(id, chain);
                                }
                            }
                            return t;
                        }
                        Err(resolved) => operands = Some(resolved),
                    }
                }
                self.semantic_alias_ctor = None;
                let ctor = self.resolve_type_ctor(f);
                let alias_ctor = self.semantic_alias_ctor.take();
                if !ast.notes.infix_type_ops.is_empty() && ast.notes.infix_type_ops.binary_search(&f).is_ok() {
                    self.infix_type_written(f);
                }
                // `typedAppliedTypeTree`'s `tpt1.tpe.dealiasKeepAnnotsAndOpaques`, before the arguments are typed.
                if !self.binder_completing.is_empty() && self.dealias_read_at(ctor, span) {
                    return ERROR;
                }
                if let Type::Ctor(c) = self.types.get(ctor) {
                    if self.types.is_op_class(c) && Some(c) != self.b.cons_tuple {
                        return self.type_level_op(c, args);
                    }
                }
                let params: Vec<TParamId> = match self.types.get(ctor) {
                    Type::Ctor(c) => {
                        self.class_tparam_infos(c);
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
                let arg_ids: Vec<TyExprId> = ast.ty_list(args).to_vec();
                let mut resolved = Vec::with_capacity(arg_ids.len());
                // A wildcard argument's two ends as written, resolved where it is written, for its bounds' check: the
                // application's own argument for a variant parameter is one of them (`TypeOps.boundsViolations`
                // reads the written argument's bounds, `argForParam` the application's).
                let mut ends: Vec<Option<(TypeId, TypeId)>> = Vec::with_capacity(arg_ids.len());
                for (i, &a) in arg_ids.iter().enumerate() {
                    if let Some(ops) = operands {
                        resolved.push(ops[i]);
                        ends.push(None);
                        continue;
                    }
                    if matches!(ast.ty(a), TyExpr::Wildcard) || self.unbound_type_var(a) {
                        resolved.push(match params.get(i).map_or(0, |&p| self.syms.tparam(p).variance) {
                            1 => ANY,
                            -1 => NOTHING,
                            _ => WILD,
                        });
                        ends.push((!self.unbound_type_var(a)).then_some((NOTHING, ANY)));
                    } else if let TyExpr::BoundedWildcard(lo, hi) = ast.ty(a) {
                        let (lo, hi) = (self.resolve_type(lo), self.resolve_type(hi));
                        resolved.push(match params.get(i).map_or(0, |&p| self.syms.tparam(p).variance) {
                            1 => hi,
                            -1 => lo,
                            _ => self.types.bounded_wild(lo, hi),
                        });
                        ends.push(Some((lo, hi)));
                    } else {
                        ends.push(None);
                        let t = self.resolve_type_ctor(a);
                        // `adaptType`'s `etaExpand` of a bare binder as an argument (`typedArg`'s `typedType`).
                        if !self.binder_completing.is_empty() && self.eta_read_at(t, a) {
                            resolved.push(ERROR);
                            continue;
                        }
                        resolved.push(t);
                    }
                }
                if ctor == ERROR {
                    return ERROR;
                }
                if let Type::Ctor(c) = self.types.get(ctor) {
                    let expected = self.class_arity(c);
                    if expected != resolved.len() {
                        let msg = format!(
                            "{} takes {} type argument(s), {} given",
                            self.name_str(self.syms.class(c).name),
                            expected,
                            resolved.len()
                        );
                        // A broken argument may be one too many.
                        let args = resolved.clone();
                        self.error_unless_unknown(span, msg, &args);
                        return ERROR;
                    }
                }
                // `preCheckKinds`: each argument's information read as its kind is asked (`preCheckKind`), against its
                // parameter's upper bound.
                if !self.binder_completing.is_empty() && self.pre_check_applied(ctor, &params, &arg_ids, &mut resolved, span) {
                    return ERROR;
                }
                let t = self.applied_ctor(ctor, &resolved);
                self.applied_class_last = matches!(self.types.get(ctor), Type::Ctor(_));
                if t == ERROR {
                    // An argument of another kind than its parameter's is what fails a type
                    // lambda's application (`Int` for its `F[X]`).
                    let mut kinds = false;
                    if params.len() == resolved.len() && !self.is_body_file(self.env.file) {
                        for (i, (&p, &a)) in params.iter().zip(&resolved).enumerate() {
                            if !self.pre_check_kind(a, p) {
                                let msg = self.kind_mismatch(a, p);
                                self.error(ast.ty_spans[arg_ids[i].idx()], msg);
                                kinds = true;
                            }
                        }
                    }
                    if !kinds {
                        self.error(span, "this type does not take type arguments");
                    }
                } else if params.len() == resolved.len() {
                    let through = match self.types.get(ctor) {
                        Type::Lambda(_, body) => match self.types.get(body) {
                            Type::Nested(p, class) => self.types.named_class(class).map(|c| (p, c)),
                            _ => None,
                        },
                        _ => None,
                    };
                    let class = match self.types.get(ctor) {
                        Type::Ctor(c) => Some(c),
                        _ => None,
                    };
                    // A nested class's bounds name its outer class's parameters: seen from the prefix, they are its arguments
                    // (`paramInfoAsSeenFrom`).
                    let through = through.map(|(p, c)| (p, c, false));
                    let outer = match through {
                        Some((p, c, _)) => match self.syms.class(c).owner {
                            crate::symbols::Owner::Class(oc) => {
                                let under = self.path_underlying(p);
                                self.base_type(under, oc).map(|base| self.owner_subst(base)).unwrap_or_default()
                            }
                            _ => Vec::new(),
                        },
                        None => Vec::new(),
                    };
                    let top = self.unchecked_top == Some(id);
                    self.pattern_type_depth += top as u32;
                    self.check_type_args_through(&params, &resolved, &arg_ids, &ends, t, through, class, outer, false);
                    self.pattern_type_depth -= top as u32;
                } else if params.is_empty() && !self.is_body_file(self.env.file) && self.pattern_type_depth == 0 && self.unchecked_top != Some(id) {
                    // An abstract type member's or a higher-kinded type parameter's application: its own parameters'
                    // bounds (`checkAppliedType`'s `tycon.tpe.typeParams`, a `LambdaParam` of the bound's lambda); none
                    // in a pattern or a match type's case, nor of a match type's selector or bound itself.
                    if let Some((own, outer, seen_from)) = self.applied_abstract_params(ctor) {
                        if own.len() == resolved.len() {
                            self.check_type_args_through(&own, &resolved, &arg_ids, &ends, t, seen_from, None, outer, true);
                        }
                    }
                }
                if self.declaring > 0 && t != ERROR && !self.declared_views.is_empty() {
                    self.note_declared_application(id, f, ctor, &arg_ids, &resolved);
                }
                let t = if !self.transparent.is_empty() { self.applied_external_opaque(f, t) } else { t };
                match alias_ctor {
                    // An eta-reduction's application is its right side (`appliedTo`'s `followAlias`): no alias kept.
                    Some(a) if t != ERROR && !self.alias_follows(a) => {
                        let args = self.types.list(&resolved);
                        self.types.retained(t, Retention::Alias(a, args))
                    }
                    _ => t,
                }
            }
            TyExpr::Fun(params, ret) | TyExpr::CtxFun(params, ret) if ast.fun_param_names(id).is_some() => {
                let names = ast.fun_param_names(id).unwrap_or_default();
                let ctx = matches!(ast.ty(id), TyExpr::CtxFun(..));
                self.resolve_named_fun(params, names, ret, ctx, span)
            }
            TyExpr::Fun(params, ret) => {
                let mut ps: Vec<TypeId> = ast
                    .ty_list(params)
                    .to_vec()
                    .iter()
                    .map(|&p| match ast.ty(p) {
                        TyExpr::ByName(inner) => {
                            let t = self.resolve_type(inner);
                            self.by_name_type(t)
                        }
                        _ => self.resolve_type(p),
                    })
                    .collect();
                let mut r = self.resolve_type(ret);
                // `FunctionN` applied (`preCheckKinds`).
                if !self.binder_completing.is_empty() && self.pre_check_fun(params, ret, &mut ps, &mut r, span) {
                    return ERROR;
                }
                self.fun_type(&ps, r)
            }
            TyExpr::CtxFun(params, ret) => {
                let mut ps: Vec<TypeId> =
                    ast.ty_list(params).to_vec().iter().map(|&p| self.resolve_type(p)).collect();
                let mut r = self.resolve_type(ret);
                if !self.binder_completing.is_empty() && self.pre_check_fun(params, ret, &mut ps, &mut r, span) {
                    return ERROR;
                }
                self.ctx_fun_type(&ps, r)
            }
            TyExpr::Tuple(elems) => {
                // `(=> A)` that no `=>` makes a function's parameters (a self type `self: (=> A) =>`).
                if let Some(&p) = ast.ty_list(elems).iter().find(|&&p| matches!(ast.ty(p), TyExpr::ByName(_))) {
                    let span = ast.ty_spans[p.idx()];
                    self.error_by(crate::source::Group::Parser, span, "a by-name type can only be the type of a parameter");
                    return ERROR;
                }
                let mut es: Vec<TypeId> =
                    ast.ty_list(elems).to_vec().iter().map(|&p| self.resolve_type(p)).collect();
                if es.is_empty() {
                    return self.b.t_unit;
                }
                // `TupleN` applied (`preCheckKinds`).
                if !self.binder_completing.is_empty() {
                    let ids = ast.ty_list(elems).to_vec();
                    if self.pre_check_unbounded(&mut es, &ids, span).is_err() {
                        return ERROR;
                    }
                }
                self.tuple_type(&es)
            }
            TyExpr::NamedTuple(names, elems) => {
                let names: Vec<Name> = ast.name_lists[names.range()].to_vec();
                let es: Vec<TypeId> =
                    ast.ty_list(elems).to_vec().iter().map(|&p| self.resolve_type(p)).collect();
                self.named_tuple_type(&names, &es, span)
            }
            TyExpr::Union(a, b) => {
                if self.deps.is_some() {
                    self.deps_written_name("|");
                }
                let (mut x, mut y) = (self.resolve_type(a), self.resolve_type(b));
                // `typedInfixOp` types it as an applied type (`preCheckKinds` of its operands, then `checkSimpleKinded`).
                if !self.binder_completing.is_empty() && self.check_simple_kinded_force(&mut x, &mut y, a, b, span) {
                    return ERROR;
                }
                if self.declaring > 0 {
                    self.note_declared_union(id, (a, x), (b, y));
                }
                self.types.union(x, y)
            }
            TyExpr::Inter(a, b) => {
                if self.deps.is_some() {
                    self.deps_written_name("&");
                }
                let (mut x, mut y) = (self.resolve_type(a), self.resolve_type(b));
                if !self.binder_completing.is_empty() && self.check_simple_kinded_force(&mut x, &mut y, a, b, span) {
                    return ERROR;
                }
                if self.declaring > 0 && !self.declared_views.is_empty() {
                    self.note_declared_inter(id, (a, x), (b, y));
                }
                self.types.inter(x, y)
            }
            // A by-name parameter's view is its type's (`ParamSig::by_name` says the rest); a
            // repeated one's erases as its sequence.
            TyExpr::ByName(t) | TyExpr::Unchecked(t) => {
                let inner = self.resolve_type(t);
                if self.declaring > 0 && !self.declared_views.is_empty() {
                    self.note_declared_through(id, t);
                }
                inner
            }
            // `T @A`: the annotated type where `A` resolves to `RuntimeChecked`, as dotty's
            // `AnnotatedType` (`Typer.typedAnnotated`); any other annotation leaves `T`.
            TyExpr::Annotated(t, class) => {
                let inner = self.resolve_type(t);
                if self.declaring > 0 && !self.declared_views.is_empty() {
                    self.note_declared_through(id, t);
                }
                let annot = class.map(|path| self.annotation_class(path));
                let checked = annot.map_or(true, |k| k.is_some_and(|k| self.class_path(k) == "scala.annotation.internal.RuntimeChecked"));
                let t = if inner != ERROR && checked && !matches!(self.types.get(inner), Type::Annotated(_)) { self.types.mk(Type::Annotated(inner)) } else { inner };
                // Under semantic typing the annotation is retained, dotty's `AnnotatedType` (TypeOps reads its class),
                // with the types of its arguments' trees, which a map maps (`Annotation.mapWith`). For SemanticDB's
                // occurrences alone (`sem_records`) the arguments' trees are typed as well and nothing is retained: a
                // definition inside them (`T @Ann({ type L = T; 1 })`) is a declaration of the document.
                match annot {
                    Some(Some(k)) if (self.semantic || self.sem_records) && t != ERROR => {
                        let file = self.env.file;
                        let instances = &self.ast(file).annotated_instances;
                        let at = instances.partition_point(|&(x, _)| x < id);
                        let instance = instances.get(at).filter(|&&(x, _)| x == id).map(|&(_, e)| e);
                        let args = instance.map(|e| self.annotation_argument_types(file, e)).unwrap_or_default();
                        if self.semantic {
                            let args = self.types.list(&args);
                            self.types.retained(t, Retention::Annot(k, args))
                        } else {
                            t
                        }
                    }
                    _ => t,
                }
            }
            TyExpr::Repeated(t) => self.resolve_type(t),
            TyExpr::UncheckedVariance(t) => {
                let inner = self.resolve_type(t);
                if self.declaring > 0 && !self.declared_views.is_empty() {
                    self.note_declared_through(id, t);
                }
                self.unchecked_variance.insert((self.env.file, id), inner);
                if self.forked && !self.unchecked_variance.to_shared {
                    self.pending_shared.push(super::PendingShared::Variance((self.env.file, id), inner));
                }
                inner
            }
            TyExpr::Wildcard => ANY,
            TyExpr::BoundedWildcard(_, hi) => self.resolve_type(hi),
            TyExpr::TypeVar(n) => match self.case_binders.iter().rev().find(|(m, _)| *m == n) {
                Some(&(_, b)) => b,
                None => match self.inline.pat_vars.iter().rev().find(|(m, _)| *m == n) {
                    Some(&(_, v)) => v,
                    None => ANY,
                },
            },
            // dotty's `Desugar.makePolyFunctionType`: the `apply` of the function type's
            // parameters, `x$1`.. where it names none, checked as any `PolyFunction`'s
            // (`Checking.checkPolyFunctionType`).
            TyExpr::PolyFun(params, fun) => {
                let span = ast.ty_spans[id.idx()];
                let names: Vec<Name> = ast.name_lists[params.range()].to_vec();
                let bounds = ast.lambda_bounds.iter().find(|(l, _)| *l == id).map(|&(_, bl)| bl);
                // The refinement's `apply` owns what is inside (`makePolyFunctionType`), no type definition.
                let type_def = self.type_def_frames.take();
                if !ast.notes.binder_annots.is_empty() {
                    self.binder_annotations(ast::BinderClause::PolyFun(id));
                }
                let (ids, ps) = self.poly_params(&names, bounds, ast::BinderClause::PolyFun(id));
                let f = self.resolve_type(fun);
                let f = self.poly_function_apply(f, span);
                self.env.frames.pop();
                self.type_def_frames = type_def;
                let _ = ids;
                if let Some(sig) = self.named_apply_sig(f) {
                    self.check_poly_function_apply(&sig, span);
                }
                self.poly_type(&ps, f)
            }
            TyExpr::Match(scrut, cases) => {
                // `typedMatchTypeTree`'s `sel1Tpe.isLambdaSub` reads the scrutinee's information, a cycle at the
                // tree's point, its `match`.
                if !self.binder_completing.is_empty() {
                    let outer = self.unchecked_top.replace(scrut);
                    let s = self.resolve_type(scrut);
                    self.unchecked_top = outer;
                    if let Err(cycle) = self.hk_result_reads(s) {
                        let at = ast.notes.match_keywords.binary_search_by_key(&id, |&(t, _)| t).ok().map_or(span, |k| ast.notes.match_keywords[k].1);
                        self.report_cyclic(cycle, at);
                        return ERROR;
                    }
                }
                self.match_type_expr(scrut, cases)
            }
            TyExpr::MatchCase(..) => ERROR,
            TyExpr::MainParam(def, n) => self.main_param_type(def, n),
            TyExpr::Resolved(t) => {
                // A type the loader mapped into a library body, the base's: in the reader's view.
                let t = self.types.import(t);
                self.subst_inline_tparams(t)
            }
            TyExpr::Lambda(params, body) => {
                let names: Vec<Name> = ast.name_lists[params.range()].to_vec();
                // The bounds of the parameters (`[x <: Node] =>> SynEv[x]`), which may name
                // each other, so they are resolved with the parameters in scope.
                let bounds = ast.lambda_bounds.iter().find(|(l, _)| *l == id).map(|&(_, bl)| bl);
                // Its binders' annotations (`annotContext`): a lambda's before its binders exist, a type
                // definition's own clause's with them.
                let annotated = !ast.notes.binder_annots.is_empty();
                if annotated {
                    self.binder_annotations(ast::BinderClause::Lambda(id));
                }
                let (_, ps) = self.poly_params(&names, bounds, ast::BinderClause::Lambda(id));
                // A clause read for its kind alone (`make_tparams`) has no result yet: the bound
                // written after it is resolved with the parameter's bounds.
                let b = if self.kind_only_bound { ANY } else { self.resolve_type(body) };
                self.env.frames.pop();
                let l = self.types.list(&ps);
                self.types.mk(Type::Lambda(l, b))
            }
            TyExpr::Singleton(path) => self.singleton_type(path, span),
            TyExpr::Project(q, n) => {
                // A type constructor has no members (dotty's E007 against `?{ T: ? }`).
                let prefix = self.resolve_type_ctor(q);
                // The qualifier typed against the selection (`SelectionProto.hasUnknownMembers`) reads its information,
                // before PostTyper's legal-path check.
                if !self.binder_completing.is_empty() {
                    if let Err(cycle) = self.has_unknown_members_reads(prefix) {
                        self.report_cyclic(cycle, ast.ty_spans[q.idx()]);
                        return ERROR;
                    }
                }
                if let Type::Ctor(c) = self.types.get(prefix) {
                    let msg = super::expr::mismatch_message(&self.name_str(self.syms.class(c).name), &format!("?{{ {}: ? }}", self.name_str(n)), &Default::default());
                    self.error(self.cur_ast().ty_spans[q.idx()], msg);
                    return ERROR;
                }
                let prefix = self.normalize(prefix);
                let prefix = self.seen_from_receiver_paths(prefix);
                if prefix == ERROR {
                    return ERROR;
                }
                // `p.type#T` is `p.T`, dotty's `TypeRef(p.type, T)`.
                if self.types.is_path(prefix) {
                    if let Some(t) = self.member_type(prefix, n) {
                        return t;
                    }
                }
                let prefix = self.dealias(prefix);
                // A refined type projects its refinement's member (`Zippable.Out[A, B, C]#Out`).
                if !matches!(self.types.get(prefix), Type::Class(..) | Type::Refined(..) | Type::Nested(..) | Type::Rec(_)) {
                    let msg = format!("{} is not a legal path\nsince it is not a concrete type", self.show(prefix));
                    self.error_by(crate::source::Group::PostTyper, span, msg);
                    return ERROR;
                }
                match self.member_type(prefix, n) {
                    Some(t) => t,
                    None => {
                        let hint = self.dynamic_hint(prefix);
                        let msg = format!("type {} is not a member of {}{}", self.name_str(n), self.show(prefix), hint);
                        self.error(span, msg);
                        ERROR
                    }
                }
            }
            TyExpr::Refined(parent, members) => {
                // `refinedTypeToClass`' `stripToCore` reads the parent's information.
                if !self.binder_completing.is_empty() {
                    let p = self.resolve_type(parent);
                    if let Err(cycle) = self.strip_to_core_reads(p) {
                        self.report_cyclic(cycle, span);
                        return ERROR;
                    }
                }
                // The refinement's class owns its members, no type definition around it.
                let type_def = self.type_def_frames.take();
                let t = self.refined_type(parent, members, span);
                self.type_def_frames = type_def;
                if self.declaring > 0 && !self.declared_views.is_empty() {
                    self.note_declared_refined(id, parent, t);
                }
                t
            }
            TyExpr::Lit(e) => self.resolve_literal_type(e, span),
            TyExpr::Error => {
                self.error_nodes += 1;
                ERROR
            }
        }
    }

    /// `T { type A = X; def m: R }`: the parent with each member as a refinement, a term
    /// member as a symbol carrying its signature.
    #[cold]
    fn refined_type(&mut self, parent: TyExprId, members: ListRef, span: Span) -> TypeId {
        let head = self.resolve_type_ctor(parent);
        if let Type::Ctor(c) = self.types.get(head) {
            let msg = format!("Missing type parameter for {}", self.name_str(self.syms.class(c).name));
            self.error(self.cur_ast().ty_spans[parent.idx()], msg);
            return ERROR;
        }
        let mut t = self.resolve_type(parent);
        if t == ERROR {
            return ERROR;
        }
        let parent_ty = t;
        let ast = self.cur_ast();
        let file = self.env.file;
        let mut terms: Vec<(Name, SymId, Span)> = Vec::new();
        // The members are indexed first, so that each names the others wherever they stand.
        let types: Vec<(Name, usize)> = ast
            .def_list(members)
            .iter()
            .enumerate()
            .filter(|&(_, &d)| matches!(ast.def(d).kind, DefKind::TypeAlias { .. }))
            .map(|(i, &d)| (ast.def(d).name, i))
            .collect();
        let type_defs: Vec<(Name, ast::DefId, usize)> = ast
            .def_list(members)
            .iter()
            .enumerate()
            .filter(|&(_, &d)| matches!(ast.def(d).kind, DefKind::TypeAlias { .. }))
            .map(|(i, &d)| (ast.def(d).name, d, i))
            .collect();
        let mut term_syms: Vec<(Name, SymId, usize)> = Vec::new();
        for (i, &d) in ast.def_list(members).iter().enumerate() {
            let def = ast.def(d);
            let kind = match &def.kind {
                DefKind::Fun(_) => SymKind::Def,
                DefKind::Val { .. } => SymKind::Val,
                _ => continue,
            };
            let sym = self.syms.new_sym(def.name, kind, def.mods | mods::ABSTRACT, Owner::Local, file, Some(d), def.span);
            self.def_syms.insert(file.0 as usize, d, sym);
            term_syms.push((def.name, sym, i));
        }
        self.refine_scopes.push(RefineScope {
            frame_depth: self.env.frames.len(),
            types,
            terms: term_syms.clone(),
            type_defs,
            resolved: Vec::new(),
            completing: Vec::new(),
            current: 0,
            parent: parent_ty,
            infos: Vec::new(),
            referenced: false,
        });
        for (at, &d) in ast.def_list(members).iter().enumerate() {
            if let Some(scope) = self.refine_scopes.last_mut() {
                scope.current = at;
            }
            let def = ast.def(d);
            let r = match &def.kind {
                DefKind::TypeAlias { .. } => {
                    let k = self.refine_scopes.len() - 1;
                    match self.refine_scopes[k].resolved.iter().find(|&&(n, _)| n == def.name) {
                        Some(&(_, r)) => r,
                        None => self.complete_refinement_member(k, def.name, d),
                    }
                }
                DefKind::Val { .. } | DefKind::Fun(_) => {
                    let kind = match &def.kind {
                        DefKind::Fun(_) => SymKind::Def,
                        _ => SymKind::Val,
                    };
                    let Some(&(_, sym, _)) = term_syms.iter().find(|&&(_, _, i)| i == at) else { continue };
                    terms.push((def.name, sym, def.span));
                    let sig = self.sig_arc(sym);
                    if kind == SymKind::Val {
                        let r = self.types.refine(Refinement::Val(def.name, sym, sig.ret));
                        t = self.types.mk(Type::Refined(t, r));
                        continue;
                    }
                    Refinement::Term(def.name, sym, self.sig_types(&sig))
                }
                _ => {
                    self.error_by(crate::source::Group::Parser, def.span, "refinement cannot have a body");
                    continue;
                }
            };
            let _ = span;
            let r = self.types.refine(r);
            t = self.types.mk(Type::Refined(t, r));
        }
        let scope = self.refine_scopes.pop().expect("the refinement's scope");
        self.check_refinement_members(parent_ty, &terms);
        if !scope.referenced {
            return t;
        }
        let spans: Vec<(Name, Span)> = ast.def_list(members).iter().map(|&d| (ast.def(d).name, ast.def(d).span)).collect();
        self.close_refinement(t, &spans)
    }

    /// The completer of the type member `name` (definition `d`) of the `k`th open refinement
    /// (dotty's refinement class's member completer, `typedRefinedTypeTree`'s class scope): its
    /// info resolved in the refinement's own scope, at its own place, whichever member names it
    /// first, and kept for the refinement.
    fn complete_refinement_member(&mut self, k: usize, name: Name, d: ast::DefId) -> Refinement {
        let at = self.refine_scopes[k].type_defs.iter().find(|&&(n, _, _)| n == name).map_or(self.refine_scopes[k].current, |&(_, _, i)| i);
        let inner = self.refine_scopes.split_off(k + 1);
        let frames = self.env.frames.split_off(self.refine_scopes[k].frame_depth.min(self.env.frames.len()));
        let outer_at = std::mem::replace(&mut self.refine_scopes[k].current, at);
        self.refine_scopes[k].completing.push(name);
        let def = self.cur_ast().def(d);
        let r = self.resolve_refinement_type_member(def.name, &def.kind);
        let scope = &mut self.refine_scopes[k];
        scope.completing.retain(|&n| n != name);
        scope.current = outer_at;
        scope.resolved.push((name, r));
        let info = match r {
            Refinement::Alias(_, x) => super::members::MemberInfo::Alias(x),
            Refinement::Bounds(_, lo, hi) => super::members::MemberInfo::Bounds(lo, hi),
            _ => super::members::MemberInfo::Bounds(NOTHING, ANY),
        };
        scope.infos.retain(|&(n, _)| n != name);
        scope.infos.push((name, info));
        self.env.frames.extend(frames);
        self.refine_scopes.extend(inner);
        r
    }

    /// A refinement's type member `name` of the definition `kind`, resolved in the refinement's
    /// scope: an alias, or bounds, a parameterized one over its parameters.
    fn resolve_refinement_type_member(&mut self, name: Name, kind: &DefKind) -> Refinement {
        let DefKind::TypeAlias { tparams, rhs, lower, upper } = kind else { return Refinement::Bounds(name, NOTHING, ANY) };
        let ids = self.make_tparams(tparams);
        self.env.frames.push(Frame::Locals { names: Vec::new(), tparams: ids.clone(), givens: Vec::new(), classes: Vec::new(), aliases: Vec::new(), owner: self.sites.owners.len() as u32 });
        self.resolve_tparam_bounds(tparams, &ids);
        let over = |t: &mut Self, ty: TypeId| {
            if ids.is_empty() {
                return ty;
            }
            let ps: Vec<TypeId> = ids.iter().map(|&(_, p)| t.types.param(p)).collect();
            let l = t.types.list(&ps);
            t.types.mk(Type::Lambda(l, ty))
        };
        let r = match rhs {
            Some(rhs) => {
                // A member named in its own right-hand side (a recursive match type) has the
                // bound written for it there.
                if let Some(b) = upper {
                    let hi = self.resolve_type(*b);
                    let hi = over(self, hi);
                    self.note_refinement_info(name, super::members::MemberInfo::Bounds(NOTHING, hi));
                }
                let ty = self.resolve_type_ctor(*rhs);
                Refinement::Alias(name, over(self, ty))
            }
            None => {
                let lo = lower.map_or(NOTHING, |b| self.resolve_type(b));
                let hi = upper.map_or(ANY, |b| self.resolve_type(b));
                // A higher-kinded member keeps its parameters in its upper bound, `[A] =>> Any`
                // where none is written, as dotty's `TypeBounds` over an `HKTypeLambda`: their
                // variances are the member's.
                let (lo, hi) = (if self.canon(lo) == NOTHING { lo } else { over(self, lo) }, if self.canon(hi) == ANY && ids.is_empty() { hi } else { over(self, hi) });
                Refinement::Bounds(name, lo, hi)
            }
        };
        self.env.frames.pop();
        r
    }

    /// `this` inside a refinement: the refinement class's own, its self (`TypeAssigner.assignType`
    /// substitutes the class's `this` by the `RecThis` of the `RecType`).
    fn refinement_this(&mut self, q: TyExprId) -> Option<TypeId> {
        if self.refine_scopes.is_empty() || !matches!(self.cur_ast().ty(q), TyExpr::Name(names::THIS)) {
            return None;
        }
        if let Some(scope) = self.refine_scopes.last_mut() {
            scope.referenced = true;
        }
        Some(self.types.mk(Type::RecThis(0)))
    }

    fn note_refinement_info(&mut self, name: Name, info: super::members::MemberInfo) {
        if let Some(scope) = self.refine_scopes.last_mut() {
            scope.infos.retain(|&(n, _)| n != name);
            scope.infos.push((name, info));
        }
    }

    /// The type member `name` of the refined type `RecThis(k)` while its members are resolved:
    /// its own as resolved so far, else its parent's seen through it.
    pub(super) fn refine_scope_member(&mut self, k: u32, name: Name, prefix: TypeId) -> Option<super::members::MemberInfo> {
        let i = self.refine_scopes.len().checked_sub(1 + k as usize)?;
        if let Some(&(_, info)) = self.refine_scopes[i].infos.iter().find(|&&(n, _)| n == name) {
            return Some(info);
        }
        // A later member named by an earlier one: its completer runs now; one already running
        // is abstract meanwhile.
        if let Some(&(_, d, _)) = self.refine_scopes[i].type_defs.iter().find(|&&(n, _, _)| n == name) {
            if self.refine_scopes[i].completing.contains(&name) {
                return Some(super::members::MemberInfo::Bounds(NOTHING, ANY));
            }
            return match self.complete_refinement_member(i, name, d) {
                Refinement::Alias(_, x) => Some(super::members::MemberInfo::Alias(x)),
                Refinement::Bounds(_, lo, hi) => Some(super::members::MemberInfo::Bounds(lo, hi)),
                _ => None,
            };
        }
        let parent = self.refine_scopes[i].parent;
        self.member_in_parent_of_scope(parent, name, prefix)
    }

    /// A name inside a refinement that one of the refinements being resolved has as a type
    /// member, its own or its parent's: that member of the refined type, `RecThis(k).T` for the
    /// `k`th refinement out. A frame opened inside a refinement (a member's type parameters)
    /// binds first.
    fn refinement_member(&mut self, n: Name, span: Span) -> Option<TypeId> {
        let mut upper = self.env.frames.len();
        for k in (0..self.refine_scopes.len()).rev() {
            let depth = self.refine_scopes[k].frame_depth;
            let bound_inside = (depth..upper).any(|i| match &self.env.frames[i] {
                Frame::Locals { tparams, classes, aliases, .. } => tparams.iter().any(|&(m, _)| m == n) || classes.iter().any(|&(m, _)| m == n) || aliases.iter().any(|&(m, _)| m == n),
                Frame::Class(_) | Frame::Ctor(_) => false,
            });
            if bound_inside {
                return None;
            }
            upper = depth;
            let own = self.refine_scopes[k].types.iter().find(|&&(m, _)| m == n).map(|&(_, at)| at);
            let parent = self.refine_scopes[k].parent;
            if own.is_none() && self.type_member(parent, n).is_none() {
                continue;
            }
            if own.is_some_and(|at| at >= self.refine_scopes[k].current) {
                self.warn(span, "forward reference in refinement is deprecated");
            }
            // The refinements inside the one named are closed too, which lowers the index past
            // a binder they do not keep.
            for scope in &mut self.refine_scopes[k..] {
                scope.referenced = true;
            }
            let this = self.types.mk(Type::RecThis((self.refine_scopes.len() - 1 - k) as u32));
            return Some(self.types.mk(Type::Member(this, n)));
        }
        None
    }

    /// A path's head inside a refinement that one of the refinements being resolved has as a
    /// term member, its own or its parent's: that member of the refined type, `RecThis(k).a`
    /// (a `val`'s path; a `def` is none). A local of a frame opened inside the refinement (a
    /// member's parameter) binds first.
    fn refinement_term_member(&mut self, n: Name, span: Span) -> Option<Result<TypeId, SymId>> {
        let mut upper = self.env.frames.len();
        for k in (0..self.refine_scopes.len()).rev() {
            let depth = self.refine_scopes[k].frame_depth;
            let bound_inside = (depth..upper).any(|i| matches!(&self.env.frames[i], Frame::Locals { names, .. } if names.iter().any(|&(m, _)| m == n)));
            if bound_inside {
                return None;
            }
            upper = depth;
            let own = self.refine_scopes[k].terms.iter().find(|&&(m, _, _)| m == n).map(|&(_, s, at)| (s, at));
            let sym = match own {
                Some((s, _)) => s,
                None => {
                    let parent = self.refine_scopes[k].parent;
                    match self.find_member(parent, n) {
                        Some((s, _)) => s,
                        None => continue,
                    }
                }
            };
            if own.is_some_and(|(_, at)| at >= self.refine_scopes[k].current) {
                self.warn(span, "forward reference in refinement is deprecated");
            }
            for scope in &mut self.refine_scopes[k..] {
                scope.referenced = true;
            }
            let this = self.types.mk(Type::RecThis((self.refine_scopes.len() - 1 - k) as u32));
            let info = self.syms.sym(sym);
            return Some(match info.kind {
                SymKind::Val | SymKind::Given if !info.by_name => Ok(self.types.mk(Type::Select(this, sym))),
                _ => Err(sym),
            });
        }
        None
    }

    /// The refined chain `t` whose members name the refined type, closed over it as dotty's
    /// `TypeAssigner.assignType` closes a refinement over its class's `this`: a member the
    /// refinement fixes is replaced by what it equals where it is named (as a prefix that fixes a
    /// member replaces it), and the chain is bound by a `Rec` only where a member still names
    /// the refined type (`RecType.closeOver`), the outer refinements' indices lowered otherwise.
    /// Whether an alias's right-hand side is a match type, over its type parameters or not.
    fn is_match_rhs(&self, x: TypeId) -> bool {
        match self.types.get(x) {
            Type::Lambda(_, body) => matches!(self.types.get(body), Type::Match(..)),
            Type::Match(..) => true,
            _ => false,
        }
    }

    /// The refined chain `t` whose members name the refined type, closed over it as dotty's
    /// `TypeAssigner.assignType` closes a refinement over its class's `this`: the members keep
    /// their references to each other (`RecThis(0).T`), normalised as `RecType.apply` does (a
    /// recursive type on the chain's spine merged into this one, `type T = z.T` read as `type
    /// T`), each member checked for cycles (`Checking.checkNonCyclic`, through nested recursive
    /// refinements as well), and the chain bound by a `Rec` only where a member still names the
    /// refined type (`RecType.closeOver`), the outer refinements' indices lowered otherwise.
    fn close_refinement(&mut self, t: TypeId, spans: &[(Name, Span)]) -> TypeId {
        // The members are checked where they are typed, before the binder normalises them.
        let body = self.checked_own_cycles(t, spans);
        let body = self.normalised_rec_body(body);
        if self.types.refers_to_rec(body, 0) {
            self.types.mk(Type::Rec(body))
        } else {
            self.types.open_rec(body, ANY)
        }
    }

    /// `RecType.apply`'s normalisation of the refined chain `t` about to be bound: a `Rec` on its
    /// spine (`R { type V = U }` of a recursive `R`) is merged with the new binder, and a member
    /// `type T = z.T` naming itself through the binder is the abstract `type T`.
    pub(crate) fn normalised_rec(&mut self, t: TypeId) -> TypeId {
        self.normalised_rec_body(t)
    }

    fn normalised_rec_body(&mut self, t: TypeId) -> TypeId {
        let (parent, rs) = self.types.refinements_of(t);
        let parent = match self.types.get(parent) {
            Type::Rec(b) => {
                let merged = self.types.merge_rec(b);
                self.normalised_rec_body(merged)
            }
            _ => parent,
        };
        let mut body = parent;
        for r in rs {
            let r = match self.types.refinement(r) {
                Refinement::Alias(n, x) if matches!(self.types.get(x), Type::Member(p, m) if m == n && matches!(self.types.get(p), Type::RecThis(0))) => {
                    self.types.refine(Refinement::Bounds(n, NOTHING, ANY))
                }
                _ => r,
            };
            body = self.types.mk(Type::Refined(body, r));
        }
        body
    }

    /// The refined chain `t` with each type member checked for cycles through the others as
    /// dotty's `CheckNonCyclicMap` checks a refinement class's members: an alias's right-hand side
    /// and a lower bound may name no member that comes back to it, wherever that is, inside a
    /// nested refinement or recursive type too; a refinement inside an upper bound may (an
    /// F-bound). A cyclic member is reported once, at the first one met, and its info is the error
    /// type (`IllegalCyclicTypeReference`).
    fn checked_own_cycles(&mut self, t: TypeId, spans: &[(Name, Span)]) -> TypeId {
        let (parent, rs) = self.types.refinements_of(t);
        let own: Vec<(Name, Refinement)> = rs.iter().map(|&r| self.types.refinement(r)).filter(|r| matches!(r, Refinement::Alias(..) | Refinement::Bounds(..))).map(|r| (r.name(), r)).collect();
        if own.is_empty() || !self.types.has_rec_this(t) {
            return t;
        }
        let mut cyclic: Option<Name> = None;
        for &(name, r) in &own {
            let mut locked = vec![name];
            let mut budget = 4096u32;
            if self.own_info_cyclic(r, &own, &mut locked, &mut budget) {
                cyclic = Some(name);
                break;
            }
        }
        let Some(name) = cyclic else { return t };
        let span = spans.iter().find(|&&(n, _)| n == name).map_or(Span::default(), |&(_, s)| s);
        let shown = self.name_str(name);
        self.error(span, format!("illegal cyclic type reference: alias {0} of type {0} refers back to the type itself", shown));
        let mut body = parent;
        for r in rs {
            let r = match self.types.refinement(r) {
                Refinement::Alias(n, _) | Refinement::Bounds(n, ..) if n == name => self.types.refine(Refinement::Alias(n, ERROR)),
                _ => r,
            };
            body = self.types.mk(Type::Refined(body, r));
        }
        body
    }

    /// `CheckNonCyclicMap.checkInfo` of a member's info: an alias as its lower and upper part,
    /// bounds as a lower and an upper bound, an upper part allowing cycles in nested refinements.
    fn own_info_cyclic(&mut self, r: Refinement, own: &[(Name, Refinement)], locked: &mut Vec<Name>, budget: &mut u32) -> bool {
        match r {
            // A match alias as an upper part at variance 0 (`MatchAlias`: `atVariance(0)(checkUpper(..))`).
            Refinement::Alias(_, x) if self.is_match_rhs(x) => self.own_cyclic(x, 0, 0, false, true, own, locked, budget),
            Refinement::Alias(_, x) => self.own_cyclic(x, 0, -1, false, false, own, locked, budget) || self.own_cyclic(x, 0, 1, false, true, own, locked, budget),
            Refinement::Bounds(_, lo, hi) => self.own_cyclic(lo, 0, -1, false, false, own, locked, budget) || self.own_cyclic(hi, 0, 1, false, true, own, locked, budget),
            _ => false,
        }
    }

    /// `CheckNonCyclicMap.apply` over `t`, `depth` binders inside the refinement's own: a member of
    /// the refinement named through its self (`RecThis(depth).T`) is followed into its info,
    /// locked meanwhile, a locked one met again a cycle unless `cycle_ok`; a refinement's info is
    /// checked with `cycle_ok` and `nested_ok` both `nested_ok`; a type argument with `cycle_ok`
    /// `nested_ok`, and `nested_ok` where the argument's variance differs from the position's
    /// (`mapArg`); a recursive type through its body (`tp.rebind`).
    #[allow(clippy::too_many_arguments)]
    fn own_cyclic(&mut self, t: TypeId, depth: u32, variance: i8, cycle_ok: bool, nested_ok: bool, own: &[(Name, Refinement)], locked: &mut Vec<Name>, budget: &mut u32) -> bool {
        if !self.types.has_rec_this(t) || *budget == 0 {
            return false;
        }
        *budget -= 1;
        // A retained form first: its record's types, then what it is made over.
        if self.semantic {
            if let Some((under, r)) = self.types.form_of(t) {
                return self.own_cyclic_form(depth, variance, cycle_ok, nested_ok, own, locked, budget, under, r);
            }
        }
        match self.types.get(t) {
            Type::Member(p, n) if matches!(self.types.get(p), Type::RecThis(k) if k == depth) => {
                let Some(&(_, info)) = own.iter().find(|&&(m, _)| m == n) else { return false };
                if locked.contains(&n) {
                    return !cycle_ok;
                }
                locked.push(n);
                let cyclic = match info {
                    Refinement::Alias(_, x) if self.is_match_rhs(x) => self.own_cyclic(x, 0, 0, cycle_ok, true, own, locked, budget),
                    Refinement::Alias(_, x) => self.own_cyclic(x, 0, -1, cycle_ok, nested_ok, own, locked, budget) || self.own_cyclic(x, 0, 1, cycle_ok, true, own, locked, budget),
                    Refinement::Bounds(_, lo, hi) => self.own_cyclic(lo, 0, -1, cycle_ok, nested_ok, own, locked, budget) || self.own_cyclic(hi, 0, 1, cycle_ok, true, own, locked, budget),
                    _ => false,
                };
                locked.pop();
                cyclic
            }
            Type::Member(p, _) => self.own_cyclic(p, depth, variance.max(0), false, false, own, locked, budget),
            Type::Rec(b) => self.own_cyclic(b, depth + 1, variance, cycle_ok, nested_ok, own, locked, budget),
            // `mapOver` of a match type: its scrutinee at variance 0, and each case as the
            // arguments of a `MatchCase[Pat, +Body]` (`mapArg`). A member a case names under a
            // match alias is legal (`checkUpper`'s `nestedCycleOK`); one the scrutinee names is a
            // cycle (`type A = A match { .. }`). The bound teq gives a match type without a
            // declared one is the union of its bodies (`match_type_expr`), dotty's `Any`: it is
            // checked as the bodies are.
            Type::Match(scrut, m) => {
                let info = self.types.match_info(m).clone();
                if self.own_cyclic(scrut, depth, 0, cycle_ok, nested_ok, own, locked, budget) {
                    return true;
                }
                let args: Vec<(TypeId, i8)> = info.cases.iter().flat_map(|c| [(c.pattern, 0i8), (c.body, 1i8)]).chain([(info.bound, 1i8)]).collect();
                args.into_iter().any(|(x, pv)| {
                    let nested = nested_ok || (variance != 0 && variance != pv);
                    self.own_cyclic(x, depth, variance * pv, nested_ok, nested, own, locked, budget)
                })
            }
            Type::Refined(p, r) => {
                if self.own_cyclic(p, depth, variance, cycle_ok, nested_ok, own, locked, budget) {
                    return true;
                }
                let parts: Vec<TypeId> = match self.types.refinement(r) {
                    Refinement::Alias(_, x) | Refinement::Val(_, _, x) => vec![x],
                    Refinement::Bounds(_, lo, hi) => vec![lo, hi],
                    Refinement::Term(_, _, l) => self.types.items(l).to_vec(),
                };
                parts.into_iter().any(|x| self.own_cyclic(x, depth, variance, nested_ok, nested_ok, own, locked, budget))
            }
            Type::Class(c, args) => {
                let items: Vec<TypeId> = self.types.items(args).to_vec();
                self.unmade_read(c, items.len());
                let params: Vec<i8> = self.syms.class(c).tparams.iter().map(|&p| self.syms.tparam(p).variance).collect();
                items.into_iter().enumerate().any(|(i, x)| {
                    let pv = params.get(i).copied().unwrap_or(0);
                    let nested = nested_ok || (variance != 0 && variance != pv);
                    self.own_cyclic(x, depth, variance * pv, nested_ok, nested, own, locked, budget)
                })
            }
            _ => {
                let types = self.types.clone();
                let mut parts = Vec::new();
                types.map_parts(types.underlying(t), &mut |x| {
                    parts.push(x);
                    x
                });
                parts.into_iter().any(|x| self.own_cyclic(x, depth, variance, cycle_ok, nested_ok, own, locked, budget))
            }
        }
    }

    #[cold]
    #[inline(never)]
    fn own_cyclic_form(&mut self, depth: u32, variance: i8, cycle_ok: bool, nested_ok: bool, own: &[(Name, Refinement)], locked: &mut Vec<Name>, budget: &mut u32, under: TypeId, r: crate::types::RetainId) -> bool {
        let parts = self.types.retention_types(r, false);
        return parts.into_iter().any(|x| self.own_cyclic(x, depth, variance, cycle_ok, nested_ok, own, locked, budget))
            || self.own_cyclic(under, depth, variance, cycle_ok, nested_ok, own, locked, budget);
    }

    /// The term members of a refinement of `parent` as dotty's `Typer.typedRefinedTypeTree`
    /// checks the class it makes of them: a generic member refines a member of the parent by
    /// their infos (`allOverriddenSymbols`, `refinement_info_matches`; but an `apply` where the
    /// parent is `PolyFunction` itself, the parent's type symbol), and no member's name is
    /// overloaded there, the refinement's members with the parent's that none of them matches
    /// by signature (`refinement_matches`); and, where the parent derives from
    /// `PolyFunction` (through an intersection or an alias too), as
    /// `Checking.checkPolyFunctionType` checks its method refinements: a `def`, and a `var`'s
    /// getter and setter (`Desugar.refinedTypeToClass`), a `val` left alone.
    fn check_refinement_members(&mut self, parent: TypeId, terms: &[(Name, SymId, Span)]) {
        let class = self.class_of(parent);
        let poly_function_class = self.std_class("PolyFunction");
        let exact_poly_function = matches!(self.types.get(parent), Type::Class(c, _) if Some(c) == poly_function_class);
        let derives_poly_function = poly_function_class.map_or(false, |c| self.base_type(parent, c).is_some());
        let alternatives = |w: &mut Self, name: Name| -> Vec<(SymId, TypeId)> {
            match w.find_member(parent, name) {
                Some((m, owner)) => match w.syms.alternatives(m) {
                    Some(alts) => alts.to_vec().into_iter().map(|a| (a, owner)).collect(),
                    None => vec![(m, owner)],
                },
                None => Vec::new(),
            }
        };
        for &(name, sym, span) in terms {
            let sig = self.sig_arc(sym);
            let theirs = alternatives(self, name);
            let refines = theirs.iter().any(|&(m, owner)| self.refinement_info_matches(m, owner, &sig));
            if !sig.tparams.is_empty() && !refines && !(exact_poly_function && name == names::APPLY) {
                let parent_name = match class {
                    Some(c) if c == self.b.any_ref => "type AnyRef".to_string(),
                    Some(c) => format!("{} {}", if self.syms.class(c).kind == ClassKind::Trait { "trait" } else { "class" }, self.name_str(self.syms.class(c).name)),
                    None => format!("type {}", self.show(parent)),
                };
                let msg = format!("Polymorphic refinement method {} without matching type in parent {} is no longer allowed", self.name_str(name), parent_name);
                self.error(span, msg);
                continue;
            }
            let own: Vec<SymId> = terms.iter().filter(|&&(n, ..)| n == name).map(|&(_, s, _)| s).collect();
            let mut unmatched = 0;
            for &(m, owner) in &theirs {
                let mut matched = false;
                for &s in &own {
                    let other = self.sig_arc(s);
                    if self.refinement_matches(m, owner, &other) {
                        matched = true;
                        break;
                    }
                }
                if !matched {
                    unmatched += 1;
                }
            }
            if own.len() + unmatched > 1 {
                self.error(span, "Refinements cannot introduce overloaded definitions");
                continue;
            }
            // A `var` is its getter, then its setter, whose message the getter's hides at their
            // one position (`UniqueMessagePositions`).
            let info = self.syms.sym(sym);
            let (def, var) = (info.kind == SymKind::Def, info.kind != SymKind::Def && info.mods & mods::MUTABLE != 0);
            if derives_poly_function && (def || var) {
                if name != names::APPLY {
                    self.error_by(crate::source::Group::PostTyper, span, "PolyFunction only supports apply method refinements");
                } else {
                    let getter = MethodSig::value(sig.ret);
                    self.check_poly_function_apply(if var { &getter } else { &sig }, span);
                }
            }
        }
    }

    /// A `PolyFunction`'s `apply` takes exactly one parameter list, after its type parameters,
    /// of no by-name or repeated parameter (dotty's `Definitions.isValidPolyFunctionInfo`, which
    /// `Checking.checkPolyFunctionType` checks of the refinements a source writes or desugars).
    pub(super) fn check_poly_function_apply(&mut self, sig: &MethodSig, span: Span) {
        let by_name = |w: &Self, p: &ParamSig| p.by_name || matches!(w.types.get(p.ty), Type::Class(c, _) if Some(c) == w.b.by_name);
        let valid = matches!(sig.clauses.as_slice(), [clause] if !clause.params.iter().any(|p| p.repeated || by_name(self, p)));
        if !valid {
            self.error_by(crate::source::Group::PostTyper, span, "Implementation restriction: PolyFunction apply must have exactly one parameter list and optionally type arguments. No by-name nor varags are allowed.");
        }
    }

    /// The type parameters of a type lambda or a polymorphic function type or literal, pushed as
    /// a frame the caller pops, with the bounds `bounds` (`Ast::lambda_bounds`,
    /// `Ast::poly_lambda_bounds`) resolved in their scope, as dotty's `typeParamClause` types each
    /// `TypeBoundsTree`.
    pub(super) fn poly_params(&mut self, names: &[Name], bounds: Option<ListRef>, clause: ast::BinderClause) -> (Vec<TParamId>, Vec<TypeId>) {
        let mut frame_tparams = Vec::with_capacity(names.len());
        let mut ids = Vec::with_capacity(names.len());
        let mut ps = Vec::with_capacity(names.len());
        // A binder's own clause keeps its variances (`boundsFromParams`' `paramVariance`), a lambda written none.
        let variances: Option<Box<[i8]>> = match clause {
            ast::BinderClause::Lambda(id) if !self.cur_ast().notes.clause_variances.is_empty() => self.cur_ast().clause_variances(id).map(Into::into),
            _ => None,
        };
        for (k, &n) in names.iter().enumerate() {
            let variance = variances.as_ref().and_then(|v| v.get(k).copied()).unwrap_or(0);
            let p = self.syms.new_tparam(n, variance);
            frame_tparams.push((n, p));
            ps.push(self.types.param(p));
            ids.push(p);
        }
        self.env.frames.push(Frame::Locals { names: Vec::new(), tparams: frame_tparams, givens: Vec::new(), classes: Vec::new(), aliases: Vec::new(), owner: self.sites.owners.len() as u32 });
        if let ast::BinderClause::Lambda(id) = clause {
            if !self.binder_completing.is_empty() && !self.kind_only_bound {
                self.note_own_clause(id, &ps);
            }
        }
        // The records of an own clause's binders' annotations, which their completion types (`addAnnotations`).
        let own = match clause {
            ast::BinderClause::Lambda(id) if !self.kind_only_bound && !self.cur_ast().notes.binder_annots.is_empty() => {
                self.cur_ast().notes.binder_annots.iter().filter(|r| r.clause == ast::BinderClause::Own(id)).copied().collect()
            }
            _ => Vec::new(),
        };
        if bounds.is_none() && own.is_empty() {
            self.install_clause_annotations(clause, &ids);
            return (ids, ps);
        }
        if self.kind_only_bound {
            if let Some(bl) = bounds {
                self.resolve_lambda_bounds(bl, &ids);
            }
            return (ids, ps);
        }
        // Each binder's bounds as written, its arity known before any completes (`completerTypeParams`).
        let mut written = vec![(crate::ast::NO_BOUND, crate::ast::NO_BOUND); ids.len()];
        if let Some(bl) = bounds {
            let list: Vec<TyExprId> = self.cur_ast().ty_lists[bl.range()].to_vec();
            for (k, pair) in list.chunks(2).enumerate().take(ids.len()) {
                if let [lower, upper] = *pair {
                    written[k] = (lower, upper);
                    if upper != crate::ast::NO_BOUND {
                        if let TyExpr::Lambda(own, _) = self.cur_ast().ty(upper) {
                            self.syms.tparams[ids[k].idx()].arity = own.len.min(u8::MAX as u32) as u8;
                            self.own_clause_variances(ids[k], upper);
                        }
                    }
                }
            }
        }
        let keys = match clause {
            ast::BinderClause::Lambda(id) => [Some(clause), Some(ast::BinderClause::Own(id))],
            _ => [Some(clause), None],
        };
        self.complete_clause(&ids, written, own, keys);
        self.install_clause_annotations(clause, &ids);
        (ids, ps)
    }

    /// The variances of the binder `p`'s own clause, by the lambda `upper` the parser made over it, as its
    /// `hk_variances` (`F[+X]`: a definition's parameter has them from its clause, `make_tparams`).
    fn own_clause_variances(&mut self, p: TParamId, upper: TyExprId) {
        if let Some(v) = self.cur_ast().clause_variances(upper) {
            let v: Box<[i8]> = v.into();
            self.syms.tparams[p.idx()].hk_variances = v;
        }
    }

    /// `completerTypeParams` of a binder whose bounds are being typed (`Provisional`, `typeSig`'s `dummyInfo1 =
    /// boundsFromParams(tparamSyms, TypeBounds.empty)`, `Namer.scala` 1075-1084): the parameters `ps` the lambda `id`
    /// of its own clause made, before their bounds are typed (`index(tparams)` sets `myTypeParams` first), the
    /// information the kind queries read of it until it completes (`ClauseCompletion::own`).
    #[cold]
    #[inline(never)]
    fn note_own_clause(&mut self, id: TyExprId, ps: &[TypeId]) {
        for at in (0..self.binder_completing.len()).rev() {
            let c = &self.binder_completing[at];
            let Some(i) = c.bounds.iter().position(|&(lo, hi)| lo == id || hi == id) else { continue };
            if c.states[i] == super::BinderState::Provisional && c.own[i] == crate::tir::NO_TYPE {
                let l = self.types.list(ps);
                let lambda = self.types.mk(Type::Lambda(l, ANY));
                self.binder_completing[at].own[i] = lambda;
            }
            return;
        }
    }

    /// The annotations of a clause typed before its binders were made (`binder_annotations`: a lambda's, a polymorphic
    /// function type's or literal's) installed on them (`Namer.addAnnotations`' `sym.addAnnotation`).
    fn install_clause_annotations(&mut self, clause: ast::BinderClause, ids: &[TParamId]) {
        if self.kind_only_bound || self.cur_ast().notes.binder_annots.is_empty() {
            return;
        }
        let records: Vec<ast::BinderAnnot> = self.cur_ast().notes.binder_annots.iter().filter(|r| r.clause == clause).copied().collect();
        if !records.is_empty() {
            let file = self.env.file;
            self.install_binder_annotations(file, &records, ids);
        }
    }

    /// `preCheckKinds`' reads of an applied type's arguments, a cycle reported at the applied type, `span`.
    #[cold]
    #[inline(never)]
    fn pre_check_kinds_force(&mut self, args: &[(Option<TypeId>, Option<TypeId>)], span: Span) -> Result<Vec<bool>, ()> {
        let mut kept = Vec::with_capacity(args.len());
        for &(a, hi) in args {
            // An unbounded wildcard argument: `NoType` bounds, its `TypeBounds` read by nothing.
            let Some(a) = a else {
                kept.push(true);
                continue;
            };
            match self.pre_check_kind_reads(a, hi) {
                Ok(k) => kept.push(k),
                Err(cycle) => {
                    self.report_cyclic(cycle, span);
                    return Err(());
                }
            }
        }
        Ok(kept)
    }

    /// `adaptType`'s `etaExpand` of the type `t` the expression `id` resolved to (`eta_reads`), a cycle reported there.
    #[cold]
    #[inline(never)]
    fn eta_read_at(&mut self, t: TypeId, id: TyExprId) -> bool {
        match self.eta_reads(t) {
            Ok(()) => false,
            Err(cycle) => {
                let span = self.cur_ast().ty_spans[id.idx()];
                self.report_cyclic(cycle, span);
                true
            }
        }
    }

    /// `typedAppliedTypeTree`'s `dealias` of the constructor `ctor` (`dealias_reads`), a cycle reported at the
    /// application.
    #[cold]
    #[inline(never)]
    fn dealias_read_at(&mut self, ctor: TypeId, span: Span) -> bool {
        match self.dealias_reads(ctor) {
            Ok(()) => false,
            Err(cycle) => {
                self.report_cyclic(cycle, span);
                true
            }
        }
    }

    /// `preCheckKinds(args1, paramBounds)` (`typer/Typer.scala` 2794-2802) of an applied type's arguments: each
    /// against its formal, the parameter itself (`params`, a class's or a lambda constructor's; a binder
    /// constructor's upper-bound lambda's, `tpt1.tpe.typeParams` once its information was read); an unbounded wildcard
    /// none (`NoType`); a bounded one as its `TypeBounds`, which `isRef` reads nothing of and `hkResult` reads the
    /// upper bound of (a covariant parameter's argument keeps its upper bound, a contravariant one's its lower, the
    /// upper then resolved). A cycle is reported at the application.
    #[cold]
    #[inline(never)]
    fn pre_check_applied(&mut self, ctor: TypeId, params: &[TParamId], arg_ids: &[TyExprId], resolved: &mut [TypeId], span: Span) -> bool {
        let binder_params: Vec<TParamId> = match self.types.get(ctor) {
            Type::Param(f) if params.is_empty() => match self.types.get(self.syms.tparam(f).upper) {
                Type::Lambda(l, _) => self.types.items(l).iter().filter_map(|&p| match self.types.get(p) {
                    Type::Param(p) => Some(p),
                    _ => None,
                }).collect(),
                _ => Vec::new(),
            },
            _ => Vec::new(),
        };
        let formals = if params.is_empty() { &binder_params[..] } else { params };
        let ast = self.cur_ast();
        let mut checked = Vec::with_capacity(resolved.len());
        for (i, &a) in arg_ids.iter().enumerate().take(resolved.len()) {
            let hi = formals.get(i).map(|&p| self.types.param(p));
            let arg = match ast.ty(a) {
                TyExpr::Wildcard => None,
                _ if self.unbound_type_var(a) => None,
                TyExpr::BoundedWildcard(_, hi_written) => Some(match params.get(i).map_or(0, |&p| self.syms.tparam(p).variance) {
                    1 => self.types.bounded_wild(NOTHING, resolved[i]),
                    -1 => {
                        let h = self.resolve_type(hi_written);
                        self.types.bounded_wild(resolved[i], h)
                    }
                    _ => resolved[i],
                }),
                _ => Some(resolved[i]),
            };
            checked.push((arg, if hi.is_some() { hi } else { Some(ANY) }));
        }
        let Ok(kept) = self.pre_check_kinds_force(&checked, span) else {
            return true;
        };
        // A false verdict is `preCheckKind`'s error tree: the error at the argument, which is then the error type.
        let formals: Vec<TParamId> = formals.to_vec();
        for (i, k) in kept.into_iter().enumerate() {
            if !k {
                let msg = match formals.get(i) {
                    Some(&p) => self.kind_mismatch(resolved[i], p),
                    None => self.kind_mismatch_unbounded(resolved[i]),
                };
                self.error(ast.ty_spans[arg_ids[i].idx()], msg);
                resolved[i] = ERROR;
            }
        }
        false
    }

    /// `preCheckKinds` of a constructor whose parameters are unbounded (`FunctionN`'s, `TupleN`'s, `|`'s, `&`'s): each
    /// argument against `Any`, a false verdict the kind error at the argument (`ids`), which is then the error type; a
    /// cycle reported at the application.
    #[cold]
    #[inline(never)]
    fn pre_check_unbounded(&mut self, args: &mut [TypeId], ids: &[TyExprId], span: Span) -> Result<Vec<bool>, ()> {
        let kept = self.pre_check_kinds_force(&Self::unbounded(args), span)?;
        for (i, &k) in kept.iter().enumerate() {
            if !k {
                let msg = self.kind_mismatch_unbounded(args[i]);
                let at = self.cur_ast().ty_spans[ids[i].idx()];
                self.error(at, msg);
                args[i] = ERROR;
            }
        }
        Ok(kept)
    }

    /// `preCheckKind`'s message against an unbounded parameter's bound, which shows as nothing.
    fn kind_mismatch_unbounded(&mut self, arg: TypeId) -> String {
        format!("type argument {} does not have the same kind as its bound", self.show(arg))
    }

    /// `Namer.valOrDefDefSig`'s `checkSimpleKinded` of the type `t`, a clause in completion: `hasSimpleKind`'s reads, a
    /// cycle E046 at `at` (the parameter's or the definition's tree, whose completion the read is in), a false verdict
    /// `MissingTypeParameterFor` (E056) at the type's own tree, `tpt` (`errorTree(tpt, ..)`); whether either was
    /// reported.
    #[cold]
    #[inline(never)]
    pub(super) fn simple_kinded_at(&mut self, t: TypeId, at: Span, tpt: Span) -> bool {
        match self.has_simple_kind_reads(t) {
            Ok(true) => false,
            Ok(false) => {
                let msg = format!("Missing type parameter for {}", self.show(t));
                self.error(tpt, msg);
                true
            }
            Err(cycle) => {
                self.report_cyclic(cycle, at);
                true
            }
        }
    }

    /// The arguments of a constructor whose parameters are unbounded (`FunctionN`'s, `TupleN`'s, `|`'s, `&`'s), each
    /// against `Any`.
    fn unbounded(args: &[TypeId]) -> Vec<(Option<TypeId>, Option<TypeId>)> {
        args.iter().map(|&a| (Some(a), Some(ANY))).collect()
    }

    /// `typedAppliedTypeTree` of `|` and `&` (`typer/Typer.scala` 2802-2807): `preCheckKinds`, then
    /// `checkSimpleKinded(checkNoWildcard(arg))` of each argument kept (`hasSimpleKind`'s reads), a cycle reported at
    /// the applied type.
    #[cold]
    #[inline(never)]
    fn check_simple_kinded_force(&mut self, x: &mut TypeId, y: &mut TypeId, a: TyExprId, b: TyExprId, span: Span) -> bool {
        let mut args = [*x, *y];
        let Ok(kept) = self.pre_check_unbounded(&mut args, &[a, b], span) else {
            return true;
        };
        for (i, k) in kept.into_iter().enumerate() {
            if k {
                let id = [a, b][i];
                match self.has_simple_kind_reads(args[i]) {
                    Ok(true) => {}
                    // `checkSimpleKinded`'s error tree: `MissingTypeParameterFor` at the operand.
                    Ok(false) => {
                        let msg = format!("Missing type parameter for {}", self.show(args[i]));
                        let at = self.cur_ast().ty_spans[id.idx()];
                        self.error(at, msg);
                        args[i] = ERROR;
                    }
                    Err(cycle) => {
                        self.report_cyclic(cycle, span);
                        return true;
                    }
                }
            }
        }
        (*x, *y) = (args[0], args[1]);
        false
    }

    /// `preCheckKinds` of a function type's parameters and result (`FunctionN`'s, `ContextFunctionN`'s arguments).
    #[cold]
    #[inline(never)]
    fn pre_check_fun(&mut self, params: ListRef, ret: TyExprId, ps: &mut Vec<TypeId>, r: &mut TypeId, span: Span) -> bool {
        let mut ids = self.cur_ast().ty_list(params).to_vec();
        ids.push(ret);
        let mut args = ps.clone();
        args.push(*r);
        if self.pre_check_unbounded(&mut args, &ids, span).is_err() {
            return true;
        }
        *r = args.pop().unwrap_or(ERROR);
        *ps = args;
        false
    }

    /// The kinds of the parameters `ids` of a clause read for its kind alone (`make_tparams`), by
    /// the list `bl` of their bounds (`Ast::lambda_bounds`'s layout): one whose upper bound is
    /// the lambda over its own clause takes that clause's kind; a bound that is no clause, and
    /// a lower bound, say nothing of the kind and are resolved with the parameter's bounds.
    fn resolve_lambda_bounds(&mut self, bl: ListRef, ids: &[TParamId]) {
        // A binder's bounds are its own (`typedTypeDef`'s context), no type definition's.
        let type_def = self.type_def_frames.take();
        let bounds: Vec<TyExprId> = self.cur_ast().ty_lists[bl.range()].to_vec();
        for (&id, pair) in ids.iter().zip(bounds.chunks(2)) {
            if let [_, upper] = *pair {
                if upper != crate::ast::NO_BOUND {
                    // A higher-kinded binder's bound is a type lambda over its own clause (`F[X]`'s
                    // `[X] =>> Any`, `Parser::parse_type_params_of_lambda`), dotty's kind: its
                    // arity is the binder's.
                    if let TyExpr::Lambda(own, _) = self.cur_ast().ty(upper) {
                        self.syms.tparams[id.idx()].arity = own.len.min(u8::MAX as u32) as u8;
                        self.own_clause_variances(id, upper);
                        let u = self.resolve_type(upper);
                        self.syms.tparams[id.idx()].upper = u;
                    }
                }
            }
        }
        self.type_def_frames = type_def;
    }

    /// A type variable of a pattern that no `inline match` is binding reads as a wildcard.
    fn unbound_type_var(&self, a: TyExprId) -> bool {
        match self.cur_ast().ty(a) {
            TyExpr::TypeVar(n) => self.unbound_type_var_name(n),
            _ => false,
        }
    }

    pub(super) fn unbound_type_var_name(&self, n: Name) -> bool {
        !self.inline.pat_vars.iter().any(|(m, _)| *m == n) && !self.case_binders.iter().any(|(m, _)| *m == n)
    }

    /// Each argument of a type application has the kind of its parameter, by arity, and lies
    /// within the parameter's bounds; a wildcard is not checked. The bounds are checked once
    /// every class is complete, as scalac does after typing, since a parent clause names the
    /// class being completed (`class Bar extends Foo[Bar]` for `Foo[F <: Foo[F]]`). The bounds
    /// of a class nested in a class applied through the prefix `through` gives
    /// (`Ext.this.Visitor[T]`) are seen from that prefix, as dotty sees a `TypeRef`'s class.
    #[allow(clippy::too_many_arguments)]
    fn check_type_args_through(&mut self, params: &[TParamId], args: &[TypeId], arg_asts: &[TyExprId], ends: &[Option<(TypeId, TypeId)>], app: TypeId, through: Option<(TypeId, ClassId, bool)>, class: Option<ClassId>, outer: Subst, new_site: bool) {
        let ast = self.cur_ast();
        // The bounds are instantiated with the application's arguments, a class's wildcard argument as the selection
        // of its parameter from the application, `<app>#A` (`TypeOps.boundsViolations`' `skolemizeWildcardArgs`): a
        // variant parameter's argument is the end the application keeps (`argForParam`).
        // The application's type is a class's (an alias that is the class's eta-reduction followed too): its wildcard
        // arguments are selected by the class's own parameters (`skolemizeWildcardArgs` zips the class's).
        // A variant parameter's wildcard too, from the application with its written wildcards (`app_w`), which the
        // application itself keeps as the end it collapses to (`C[? <: Int, String]#A`).
        let skolem: Option<(Vec<TParamId>, TypeId)> = match self.types.get(app) {
            // Nothing to select where no argument is a wildcard (most applications).
            _ if !ends.iter().any(Option::is_some) && !args.iter().any(|&a| self.types.is_wild(a)) => None,
            Type::Class(c, items) if self.types.items(items).len() == params.len() => {
                let mut written: Vec<TypeId> = self.types.items(items).to_vec();
                for (i, w) in written.iter_mut().enumerate() {
                    if let Some(Some((lo, hi))) = ends.get(i) {
                        *w = self.types.bounded_wild(*lo, *hi);
                    }
                }
                Some((self.syms.class(c).tparams.clone(), self.types.class(c, &written)))
            }
            _ => None,
        };
        let subst: Subst = params
            .iter()
            .zip(args)
            .enumerate()
            .map(|(i, (&p, &a))| match &skolem {
                Some((cps, app_w)) if (self.types.is_wild(a) || matches!(ends.get(i), Some(Some(_)))) && i < cps.len() => {
                    (p, self.types.mk(Type::Member(*app_w, self.syms.tparam(cps[i]).name)))
                }
                _ => (p, a),
            })
            .chain(outer)
            .collect();
        // The bounds seen from the prefix: a nested class's name its outer class's `this`, a member's its own class's.
        let seen = |t: &mut Self, b: TypeId| match through {
            Some((p, c, false)) if t.types.has_paths(b) => t.outer_seen_from(b, p, c),
            Some((p, c, true)) if t.types.has_paths(b) => t.as_seen_from(b, p, c),
            _ => b,
        };
        // A class's application with a wildcard argument: its arguments, for the F-bound narrowing at the check.
        let narrow: Vec<TypeId> = if class.is_some() && args.iter().any(|&a| self.types.is_wild(a)) { args.to_vec() } else { Vec::new() };
        // Where `caps.Pure` is reached, master's check (`check_type_arg_as_master`): its plain substitution and prefix.
        // A bound as instantiated reaches it only through an argument, a wildcard's end, the prefix or the outer
        // arguments that hold it: those are asked first, the instantiated bounds only then.
        let master_through = through.filter(|&(_, _, member)| !member).map(|(p, c, _)| (p, c));
        let bounded = |w: &mut Self, p: TParamId| w.canon(w.syms.tparam(p).upper) != ANY || w.canon(w.syms.tparam(p).lower) != NOTHING;
        let pure = if params.iter().any(|&p| bounded(self, p)) { self.pure_class() } else { None };
        let pure_in_args = pure.is_some_and(|pc| {
            args.iter().any(|&a| self.holds_class(a, pc))
                || ends.iter().flatten().any(|&(lo, hi)| self.holds_class(lo, pc) || self.holds_class(hi, pc))
                || subst.iter().any(|&(_, t)| self.holds_class(t, pc))
                || through.is_some_and(|(q, _, _)| {
                    let under = self.path_underlying(q);
                    self.holds_class(under, pc)
                })
        });
        for (i, (&p, &a)) in params.iter().zip(args).enumerate() {
            if bounded(self, p) {
                if let Some(pc) = pure {
                    let (upper, lower) = (self.syms.tparam(p).upper, self.syms.tparam(p).lower);
                    let mut reached = self.holds_class(upper, pc) || self.holds_class(lower, pc);
                    if !reached && pure_in_args {
                        let plain: Subst = params.iter().copied().zip(args.iter().copied()).collect();
                        for b in [upper, lower] {
                            let (mine, theirs) = (self.types.subst(b, &subst), self.types.subst(b, &plain));
                            let mine = seen(self, mine);
                            let theirs = match master_through {
                                Some((q, c)) if self.types.has_paths(theirs) => self.outer_seen_from(theirs, q, c),
                                _ => theirs,
                            };
                            reached |= self.holds_class(mine, pc) || self.holds_class(theirs, pc);
                        }
                        reached |= self.holds_class(a, pc) || ends.get(i).copied().flatten().is_some_and(|(lo, hi)| self.holds_class(lo, pc) || self.holds_class(hi, pc));
                    }
                    if reached {
                        if !new_site {
                            let plain: Subst = params.iter().copied().zip(args.iter().copied()).collect();
                            self.check_type_arg_as_master(p, a, arg_asts[i], &plain, master_through, class);
                        }
                        continue;
                    }
                }
            }
            if self.unbound_type_var(arg_asts[i]) || self.types.contains_error(a) {
                continue;
            }
            // A wildcard argument: its written ends against the bounds (`checkOverlapsBounds`), none in a pattern
            // (`Mode.Pattern`) and none of a higher-kinded parameter's.
            if matches!(ast.ty(arg_asts[i]), TyExpr::Wildcard | TyExpr::BoundedWildcard(..)) {
                let Some((lo, hi)) = ends.get(i).copied().flatten() else { continue };
                if self.pattern_type_depth > 0 || self.param_arity(p) > 0 || self.is_body_file(self.env.file) || self.types.contains_error(lo) || self.types.contains_error(hi) {
                    continue;
                }
                let (upper, lower) = (self.syms.tparam(p).upper, self.syms.tparam(p).lower);
                let upper = (self.canon(upper) != ANY).then(|| {
                    let u = self.types.subst(upper, &subst);
                    seen(self, u)
                });
                let lower = (self.canon(lower) != NOTHING).then(|| {
                    let l = self.types.subst(lower, &subst);
                    seen(self, l)
                });
                if upper.is_none() && lower.is_none() {
                    continue;
                }
                let span = ast.ty_spans[arg_asts[i].idx()];
                let (file, transparent, of_body) = (self.env.file, self.transparent.clone(), self.diags.of_bodies);
                self.note_rare(super::state::Rare::DeferredBounds, self.deferred_bounds.len());
                let gadt = self.gadt_in_force();
                self.deferred_bounds.push(DeferredBound { arg: a, ends: Some((lo, hi)), narrow: narrow.clone(), gadt, upper, lower, of: None, span, file, transparent, of_body, owner: self.diags.owner, definition: None });
                continue;
            }
            let span = ast.ty_spans[arg_asts[i].idx()];
            let arity = self.param_arity(p);
            // A library body's kinds were checked by scalac, against scala-library's parameters
            // (`TypeRepr.of[T <: AnyKind]`), which the std may declare of one kind only.
            if !self.is_body_file(self.env.file) && !self.pre_check_kind(a, p) {
                let msg = self.kind_mismatch(a, p);
                self.error(span, msg);
                continue;
            }
            let (upper, lower) = (self.syms.tparam(p).upper, self.syms.tparam(p).lower);
            // A higher-kinded argument is held to its bound at the end as well (`is_sub` applies
            // both to the bound's parameters), when the bounds of a parameter given as the
            // argument (`Attr[E]` in a class over `E[x] <: Event[x]`) are resolved. Where the
            // parameter has only its clause's kind yet (the class `class` is applied before its
            // completion's end, its written bound not resolved: `make_tparams`), the check reads
            // the parameter's bound when it runs, through the application's arguments. That is
            // for a class without an enclosing instance (`free_class`): an inner class's bound
            // has to be seen from the application's prefix, which that reading does not make,
            // so its check is of the bound as it stands here.
            if arity > 0 {
                if self.canon(upper) != ANY && !self.is_body_file(self.env.file) {
                    let (file, transparent) = (self.env.file, self.transparent.clone());
                    let of_body = self.diags.of_bodies;
                    let kind_alone = matches!(self.types.get(upper), Type::Lambda(_, r) if self.canon(r) == ANY);
                    let free = class.is_some_and(|c| self.free_class(c));
                    // A bound that is a kind alone (`[_] =>> Any`) is met by any argument of that kind, which
                    // `pre_check_kind` asked (`checkBounds`' kind test): no bound to compare (a refinement's own
                    // higher-kinded member, `{ type E[_[_]] }#E`, is of its kind).
                    if kind_alone && !free {
                        continue;
                    }
                    let (upper, of) = if kind_alone && free {
                        let applied: Vec<(TypeId, TypeId)> = subst.iter().map(|&(q, t)| (self.types.param(q), t)).collect();
                        (None, Some((self.types.param(p), applied)))
                    } else {
                        (Some(self.types.subst(upper, &subst)), None)
                    };
                    self.note_rare(super::state::Rare::DeferredBounds, self.deferred_bounds.len());
                    let gadt = self.gadt_in_force();
                    self.deferred_bounds.push(DeferredBound { arg: a, ends: None, narrow: Vec::new(), gadt, upper, lower: None, of, span, file, transparent, of_body, owner: self.diags.owner, definition: None });
                }
                continue;
            }
            if self.canon(upper) == ANY && self.canon(lower) == NOTHING {
                continue;
            }
            let upper = (self.canon(upper) != ANY).then(|| {
                let u = self.types.subst(upper, &subst);
                seen(self, u)
            });
            let lower = (self.canon(lower) != NOTHING).then(|| {
                let l = self.types.subst(lower, &subst);
                seen(self, l)
            });
            let file = self.env.file;
            let transparent = self.transparent.clone();
            // An argument naming a refinement's own member is checked while the refinement's
            // members are in scope, which they are no longer at the deferred checks.
            if !self.is_body_file(file) && !self.refine_scopes.is_empty() && self.types.has_rec_this(a) {
                self.bounds_projections += 1;
                let (upper, lower) = (upper.filter(|&u| !self.is_sub(a, u)), lower.filter(|&l| !self.is_sub(l, a)));
                self.bounds_projections -= 1;
                if let Some(u) = upper {
                    let msg = format!("type argument {} does not conform to upper bound {}", self.show(a), self.show(u));
                    self.error_by(crate::source::Group::PostTyper, span, msg);
                }
                if let Some(l) = lower {
                    let msg = format!("type argument {} does not conform to lower bound {}", self.show(a), self.show(l));
                    self.error_by(crate::source::Group::PostTyper, span, msg);
                }
                continue;
            }
            // A library body was checked by scalac; a later build of a watch session would
            // otherwise meet its checks.
            if !self.is_body_file(file) {
                let of_body = self.diags.of_bodies;
                self.note_rare(super::state::Rare::DeferredBounds, self.deferred_bounds.len());
                let gadt = self.gadt_in_force();
                self.deferred_bounds.push(DeferredBound { arg: a, ends: None, narrow: narrow.clone(), gadt, upper, lower, of: None, span, file, transparent, of_body, owner: self.diags.owner, definition: None });
            }
        }
    }

    /// dotc's `Checking.preCheckKind` message: the parameter's bound shown as its own clause
    /// (`[G[_]]` for `F[G[_]]`), nothing for a proper type.
    pub(super) fn kind_mismatch(&mut self, arg: TypeId, p: TParamId) -> String {
        let clause = self.kind_clause(p);
        let shown = self.show(arg);
        if clause.is_empty() {
            format!("type argument {shown} does not have the same kind as its bound")
        } else {
            format!("type argument {shown} does not have the same kind as its bound {clause}")
        }
    }

    fn kind_clause(&self, p: TParamId) -> String {
        let info = self.syms.tparam(p);
        match self.types.get(info.upper) {
            Type::Lambda(l, _) => {
                let parts: Vec<String> = self
                    .types
                    .items(l)
                    .iter()
                    .map(|&q| match self.types.get(q) {
                        Type::Param(q) => format!("{}{}", self.type_name_ref(self.syms.tparam(q).name), self.kind_clause(q)),
                        _ => "_".to_string(),
                    })
                    .collect();
                format!("[{}]", parts.join(","))
            }
            _ if info.arity > 0 => format!("[{}]", vec!["_"; info.arity as usize].join(",")),
            _ => String::new(),
        }
    }

    /// Whether `arg` has the kind of the parameter `p`, as dotc's `preCheckKind` asks it with
    /// `TypeApplications.hasSameKindAs`: the kinds of the parameters each takes, compared
    /// recursively (bounds and variances aside), `AnyKind` on either side of any kind.
    pub(super) fn has_same_kind(&mut self, arg: TypeId, p: TParamId) -> bool {
        // The usual case, a proper type for a first-order parameter: both kinds are a proper
        // type's (or the parameter's any kind), without building either.
        let info = self.syms.tparam(p);
        let upper = info.upper;
        if info.arity == 0
            && matches!(self.types.get(upper), Type::Any | Type::Class(..))
            && !matches!(self.types.get(arg), Type::Ctor(..) | Type::Lambda(..) | Type::Param(..) | Type::Decl(..) | Type::Member(..) | Type::AppMember(..) | Type::AppParam(..))
            && self.type_arity(arg) == 0
        {
            return true;
        }
        // A first-order parameter as the argument of a first-order formal, outside a binder's completion (where its
        // information is a read of its own): both `hkResult`s `NoType`, a proper type's bound read as above.
        if info.arity == 0 && matches!(self.types.get(upper), Type::Any | Type::Class(..)) && self.binder_completing.is_empty() {
            if let Type::Param(q) = self.types.get(arg) {
                let q = self.syms.tparam(q);
                if q.arity == 0 && matches!(self.types.get(q.upper), Type::Any | Type::Class(..)) {
                    return true;
                }
            }
        }
        // A bound or an argument that did not resolve says nothing of the kind (and was reported).
        if self.types.contains_error(arg) || self.types.contains_error(upper) {
            return true;
        }
        // `hasSameKindAs` itself (`has_same_kind_reads`), the formal's information its `paramBounds`; outside a binder's
        // completion it reads nothing.
        let formal = self.types.param(p);
        self.has_same_kind_reads(arg, formal).unwrap_or(true)
    }

    #[cold]
    pub(super) fn check_deferred_bounds(&mut self) {
        let outer = self.diags.of_bodies;
        let outer_owner = self.diags.owner;
        for check in std::mem::take(&mut self.deferred_bounds) {
            self.transparent = check.transparent;
            self.diags.of_bodies = check.of_body;
            self.diags.owner = check.owner;
            self.bounds_projections += 1;
            let gadt_mark = self.gadt.len();
            for &(p, t, v) in &check.gadt {
                if let Type::Param(p) = self.types.get(p) {
                    self.gadt.push((p, t, v));
                }
            }
            // A higher-kinded argument's bound: its parameter's as it is now, through the
            // application's arguments; a kind alone is no bound.
            let later = check.of.as_ref().and_then(|(p, applied)| {
                let Type::Param(p) = self.types.get(*p) else { return None };
                let upper = self.syms.tparam(p).upper;
                let subst: Subst = applied.iter().filter_map(|&(q, t)| if let Type::Param(q) = self.types.get(q) { Some((q, t)) } else { None }).collect();
                // A kind alone (`[_[_]] =>> Any`) is no bound: any argument of the kind meets it.
                let kind_alone = matches!(self.types.get(upper), Type::Lambda(_, r) if self.canon(r) == ANY);
                (self.canon(upper) != ANY && !kind_alone).then(|| self.types.subst(upper, &subst))
            });
            // A wildcard's ends: its lower end against the upper bound, its upper end against the lower bound, "does not
            // overlap" (`checkOverlapsBounds`, `DoesNotConformToBound` of a `TypeBounds`); one of equal ends is a point.
            let (lo, hi, shown, relation) = match check.ends {
                Some((lo, hi)) if lo != hi => (lo, hi, self.show_wildcard(lo, hi), "does not overlap with"),
                _ => (check.arg, check.arg, self.show(check.arg), "does not conform to"),
            };
            if let Some(u) = check.upper.or(later) {
                if !self.is_sub(lo, u) && !(check.narrow.contains(&lo) && self.fbound_narrowed(lo).is_some_and(|m| self.same_normalized(m, u))) {
                    let msg = format!("type argument {shown} {relation} upper bound {}", self.show(u));
                    // PostTyper's, which does not run after the typer reported an error: a late record.
                    self.diags.late_error_by(crate::source::Group::PostTyper, check.file, check.span, msg);
                }
            }
            if let Some(l) = check.lower {
                if !self.is_sub(l, hi) {
                    let msg = format!("type argument {shown} {relation} lower bound {}", self.show(l));
                    self.diags.late_error_by(crate::source::Group::PostTyper, check.file, check.span, msg);
                }
            }
            self.gadt.truncate(gadt_mark);
            self.bounds_projections -= 1;
        }
        self.diags.of_bodies = outer;
        self.diags.owner = outer_owner;
        self.transparent.clear();
    }

    /// The GADT constraints in force here, each parameter as its type, for a deferred check (`DeferredBound::gadt`).
    fn gadt_in_force(&mut self) -> Vec<(TypeId, TypeId, i8)> {
        if self.gadt.is_empty() {
            return Vec::new();
        }
        let gadt = self.gadt.clone();
        gadt.into_iter().map(|(p, t, v)| (self.types.param(p), t, v)).collect()
    }

    /// Master's check of one type argument of a written application (7043939d11's `check_type_args_through`'s body):
    /// no wildcard argument checked, the bounds substituted plainly and seen from a nested class's prefix, no narrowing
    /// and no GADT constraints. Taken where `caps.Pure` is reached.
    fn check_type_arg_as_master(&mut self, p: TParamId, a: TypeId, arg_ast: TyExprId, subst: &Subst, through: Option<(TypeId, ClassId)>, class: Option<ClassId>) {
        let ast = self.cur_ast();
        if matches!(ast.ty(arg_ast), TyExpr::Wildcard | TyExpr::BoundedWildcard(..)) || self.unbound_type_var(arg_ast) || self.types.contains_error(a) {
            return;
        }
        let seen = |t: &mut Self, b: TypeId| match through {
            Some((q, c)) if t.types.has_paths(b) => t.outer_seen_from(b, q, c),
            _ => b,
        };
        let span = ast.ty_spans[arg_ast.idx()];
        let arity = self.param_arity(p);
        if !self.is_body_file(self.env.file) && !self.pre_check_kind(a, p) {
            let msg = self.kind_mismatch(a, p);
            self.error(span, msg);
            return;
        }
        let (upper, lower) = (self.syms.tparam(p).upper, self.syms.tparam(p).lower);
        if arity > 0 {
            if self.canon(upper) != ANY && !self.is_body_file(self.env.file) {
                let (file, transparent) = (self.env.file, self.transparent.clone());
                let of_body = self.diags.of_bodies;
                let kind_alone = matches!(self.types.get(upper), Type::Lambda(_, r) if self.canon(r) == ANY);
                let free = class.is_some_and(|c| self.free_class(c));
                let (upper, of) = if kind_alone && free {
                    let applied: Vec<(TypeId, TypeId)> = subst.iter().map(|&(q, t)| (self.types.param(q), t)).collect();
                    (None, Some((self.types.param(p), applied)))
                } else {
                    (Some(self.types.subst(upper, subst)), None)
                };
                self.note_rare(super::state::Rare::DeferredBounds, self.deferred_bounds.len());
                self.deferred_bounds.push(DeferredBound { arg: a, ends: None, narrow: Vec::new(), gadt: Vec::new(), upper, lower: None, of, span, file, transparent, of_body, owner: self.diags.owner, definition: None });
            }
            return;
        }
        if self.canon(upper) == ANY && self.canon(lower) == NOTHING {
            return;
        }
        let upper = (self.canon(upper) != ANY).then(|| {
            let u = self.types.subst(upper, subst);
            seen(self, u)
        });
        let lower = (self.canon(lower) != NOTHING).then(|| {
            let l = self.types.subst(lower, subst);
            seen(self, l)
        });
        let file = self.env.file;
        let transparent = self.transparent.clone();
        if !self.is_body_file(file) && !self.refine_scopes.is_empty() && self.types.has_rec_this(a) {
            if let Some(u) = upper.filter(|&u| !self.is_sub(a, u)) {
                let msg = format!("type argument {} does not conform to upper bound {}", self.show(a), self.show(u));
                self.error_by(crate::source::Group::PostTyper, span, msg);
            }
            if let Some(l) = lower.filter(|&l| !self.is_sub(l, a)) {
                let msg = format!("type argument {} does not conform to lower bound {}", self.show(a), self.show(l));
                self.error_by(crate::source::Group::PostTyper, span, msg);
            }
            return;
        }
        if !self.is_body_file(file) {
            let of_body = self.diags.of_bodies;
            self.note_rare(super::state::Rare::DeferredBounds, self.deferred_bounds.len());
            self.deferred_bounds.push(DeferredBound { arg: a, ends: None, narrow: Vec::new(), gadt: Vec::new(), upper, lower, of: None, span, file, transparent, of_body, owner: self.diags.owner, definition: None });
        }
    }

    /// The class `caps.Pure` where entered: a bound or an argument reaching it is checked as master checks it
    /// (`check_type_arg_as_master`), capture checking's `dropPure` reading an alias's identity teq does not keep.
    pub(super) fn pure_class(&mut self) -> Option<ClassId> {
        self.entered_class_at(&["scala", "caps", "Pure"])
    }

    /// Whether the class `c` is a part of `t` as resolved (an alias's expansion; no alias is asked for).
    pub(super) fn holds_class(&self, t: TypeId, c: ClassId) -> bool {
        let mut seen: crate::intern::FxMap<TypeId, ()> = Default::default();
        let mut stack = vec![t];
        while let Some(u) = stack.pop() {
            if seen.insert(u, ()).is_some() {
                continue;
            }
            if matches!(self.types.get(u), Type::Class(k, _) | Type::Ctor(k) if k == c) {
                return true;
            }
            self.types.map_parts(u, &mut |part| {
                stack.push(part);
                part
            });
        }
        false
    }

    /// The type parameters of an application whose constructor is no class and no lambda, with the substitution that
    /// sees their bounds from where it is selected: a higher-kinded type parameter's own (its bound's lambda's), an
    /// abstract type member's declared ones with its owner class's parameters read from the prefix (`owner_subst`).
    #[allow(clippy::type_complexity)]
    fn applied_abstract_params(&mut self, ctor: TypeId) -> Option<(Vec<TParamId>, Subst, Option<(TypeId, ClassId, bool)>)> {
        let ids = |t: &Self, l| t.types.items(l).iter().filter_map(|&q| match t.types.get(q) {
            Type::Param(q) => Some(q),
            _ => None,
        }).collect::<Vec<TParamId>>();
        match self.types.get(ctor) {
            Type::Param(p) => match self.types.get(self.syms.tparam(p).upper) {
                Type::Lambda(l, _) => Some((ids(self, l), Vec::new(), None)),
                _ => None,
            },
            // A member being completed (its bound naming its own application, `type DD[X] <: { type DD[Y] =
            // self.DD[Y] }`) has no bounds yet: it is not completed from here.
            Type::Decl(d) => {
                let info = &self.syms.aliases[d.idx()];
                (info.bounds.is_some() && !info.tparams.is_empty()).then(|| (info.tparams.clone(), Vec::new(), None))
            }
            Type::Member(prefix, name) => {
                let d = self.type_member_alias(prefix, name)?;
                let info = &self.syms.aliases[d.idx()];
                if info.bounds.is_none() || info.tparams.is_empty() {
                    return None;
                }
                let (own, owner) = (info.tparams.clone(), info.owner);
                // The bounds are seen from the prefix: the owner's parameters are its arguments, its `this` the prefix.
                let (outer, seen_from) = match owner {
                    crate::symbols::Owner::Class(c) => {
                        let under = self.path_underlying(prefix);
                        let outer = match self.base_type(under, c) {
                            Some(base) => self.owner_subst(base),
                            None => Vec::new(),
                        };
                        (outer, Some((prefix, c, true)))
                    }
                    _ => (Vec::new(), None),
                };
                Some((own, outer, seen_from))
            }
            _ => None,
        }
    }

    /// `TypeOps.boundsViolations`' F-bound narrowing (TypeOps.scala 647-678 at 3.8.4) of the argument `a` of an
    /// application with a wildcard argument: an abstract type whose upper bound names itself (an F-bound) gets that
    /// bound with its classes' wildcard arguments selected from the applications (`massage`: `C[?, S]` to
    /// `C[C[?, S]#T0, S]`), where that changes it; an alias's application is left as it is. The bound it installs
    /// holds a check only where the checked bound is that one (scalac refuses `S <: BS[?, S] & K` at `BS[?, S]`).
    fn fbound_narrowed(&mut self, a: TypeId) -> Option<TypeId> {
        let hi = match self.types.get(a) {
            Type::Param(p) if !self.syms.tparam(p).upper_through_alias => self.syms.tparam(p).upper,
            // A member's bound as its trait declares it, in the trait's own `this` terms (the GADT bound is the
            // symbol's info's): a path to it (`h.S`) or a subtrait's `Sub.this.S` does not meet it.
            Type::Decl(_) | Type::Member(..) => {
                let d = match self.types.get(a) {
                    Type::Decl(d) => d,
                    Type::Member(prefix, name) => self.type_member_alias(prefix, name)?,
                    _ => return None,
                };
                if self.syms.aliases[d.idx()].upper_through_alias {
                    return None;
                }
                self.complete_alias(d);
                self.syms.aliases[d.idx()].bounds?.1
            }
            _ => return None,
        };
        if hi == a || !self.type_occurs(hi, a, &mut Default::default()) {
            return None;
        }
        let m = self.massage_wildcards(hi);
        (m != hi).then_some(m)
    }

    /// `massage`: a class's application with its wildcard arguments selected from it (`skolemizeWildcardArgs`),
    /// through an intersection or a union.
    fn massage_wildcards(&mut self, t: TypeId) -> TypeId {
        // An alias's application (a retained form over its expansion) is no class's.
        if matches!(self.types.form_of(t), Some((_, r)) if matches!(self.types.retention(r), crate::types::Retention::Alias(..))) {
            return t;
        }
        match self.types.get(t) {
            Type::Class(c, args) => {
                let items: Vec<TypeId> = self.types.items(args).to_vec();
                if !items.iter().any(|&a| self.types.is_wild(a)) {
                    return t;
                }
                let tparams = self.syms.class(c).tparams.clone();
                let skolem: Vec<TypeId> = items
                    .iter()
                    .zip(&tparams)
                    .map(|(&a, &p)| if self.types.is_wild(a) { self.types.mk(Type::Member(t, self.syms.tparam(p).name)) } else { a })
                    .collect();
                self.types.class(c, &skolem)
            }
            Type::Inter(a, b) => {
                let (ma, mb) = (self.massage_wildcards(a), self.massage_wildcards(b));
                if (ma, mb) == (a, b) { t } else { self.types.inter(ma, mb) }
            }
            Type::Union(a, b, _) => {
                let (ma, mb) = (self.massage_wildcards(a), self.massage_wildcards(b));
                if (ma, mb) == (a, b) { t } else { self.types.union(ma, mb) }
            }
            _ => t,
        }
    }

    /// Whether `x` is a part of `t` (`existsPart`), each part visited once.
    fn type_occurs(&self, t: TypeId, x: TypeId, seen: &mut crate::intern::FxMap<TypeId, ()>) -> bool {
        if t == x {
            return true;
        }
        if seen.insert(t, ()).is_some() {
            return false;
        }
        let mut found = false;
        self.types.map_parts(t, &mut |part| {
            if !found && self.type_occurs(part, x, seen) {
                found = true;
            }
            part
        });
        found
    }

    /// Whether two bounds are the same type once each class's wildcard argument is read with its parameter's own
    /// bounds (`TypeComparer`'s capture conversion meets a wildcard argument `& paramBounds(tparam)`, TypeComparer.scala
    /// 1893-1899 at 3.8.4): `B[P, ?]` and `B[P, ? <: String]` for `class B[P, Q <: String]` are one.
    fn same_normalized(&mut self, a: TypeId, b: TypeId) -> bool {
        if self.same_type(a, b) {
            return true;
        }
        let (na, nb) = (self.normalize_wildcards(a), self.normalize_wildcards(b));
        self.same_type(na, nb)
    }

    /// `t` with each class application's wildcard argument intersected with its parameter's declared bounds where those
    /// name none of the class's parameters and the intersection is nonempty (`normalizedArgBounds`' guards), through
    /// the applications' arguments, a selection's prefix, an intersection and a union.
    fn normalize_wildcards(&mut self, t: TypeId) -> TypeId {
        match self.types.get(t) {
            Type::Class(c, items) => {
                let items: Vec<TypeId> = self.types.items(items).to_vec();
                if items.is_empty() {
                    return t;
                }
                let tparams = self.syms.class(c).tparams.clone();
                let mut out = Vec::with_capacity(items.len());
                for (i, &a) in items.iter().enumerate() {
                    let a = self.normalize_wildcards(a);
                    let normalized = match (self.types.wild_bounds(a), tparams.get(i)) {
                        (Some((lo, hi)), Some(&p)) => {
                            let (dlo, dhi) = (self.syms.tparam(p).lower, self.syms.tparam(p).upper);
                            if self.types.names_tparam_mapped(dlo, &tparams) || self.types.names_tparam_mapped(dhi, &tparams) {
                                a
                            } else {
                                let lo2 = if self.canon(dlo) == NOTHING { lo } else if self.canon(lo) == NOTHING { dlo } else { self.types.union(dlo, lo) };
                                let hi2 = if self.canon(dhi) == ANY { hi } else if self.canon(hi) == ANY { dhi } else { self.types.inter(dhi, hi) };
                                if self.frozen_sub(lo2, hi2) { self.types.bounded_wild(lo2, hi2) } else { a }
                            }
                        }
                        _ => a,
                    };
                    out.push(normalized);
                }
                if out == items { t } else { self.types.class(c, &out) }
            }
            Type::Member(prefix, name) => {
                let p = self.normalize_wildcards(prefix);
                if p == prefix { t } else { self.types.mk(Type::Member(p, name)) }
            }
            Type::Inter(x, y) => {
                let (nx, ny) = (self.normalize_wildcards(x), self.normalize_wildcards(y));
                if (nx, ny) == (x, y) { t } else { self.types.inter(nx, ny) }
            }
            Type::Union(x, y, _) => {
                let (nx, ny) = (self.normalize_wildcards(x), self.normalize_wildcards(y));
                if (nx, ny) == (x, y) { t } else { self.types.union(nx, ny) }
            }
            _ => t,
        }
    }

    /// A wildcard argument as written from its ends (`? >: L <: H`, an end of `Nothing` or `Any` left out), as the
    /// reference's `TypeBounds` shows in a bound's message.
    fn show_wildcard(&mut self, lo: TypeId, hi: TypeId) -> String {
        let mut out = String::from("?");
        if self.canon(lo) != NOTHING {
            out.push_str(&format!(" >: {}", self.show(lo)));
        }
        if self.canon(hi) != ANY {
            out.push_str(&format!(" <: {}", self.show(hi)));
        }
        out
    }

    /// How many type arguments a type takes: a type constructor, a type lambda or a
    /// higher-kinded parameter take some, a type none.
    pub(super) fn type_arity(&self, t: TypeId) -> usize {
        match self.types.get(t) {
            Type::Ctor(c) => self.class_arity(c),
            Type::Lambda(l, _) => self.types.items(l).len(),
            // A curried alias applied to its own parameters stands for its lambda.
            Type::Alias(a, args) => {
                if self.types.items(args).len() != self.syms.aliases[a.idx()].tparams.len() {
                    return 0;
                }
                match self.types.get(self.alias_body(a)) {
                    Type::Lambda(l, _) => self.types.items(l).len(),
                    _ => 0,
                }
            }
            Type::Param(p) => self.param_arity(p),
            Type::Decl(a) => self.syms.aliases[a.idx()].tparams.len(),
            Type::Member(prefix, name) => self.type_member_arity(prefix, name),
            _ => 0,
        }
    }

    /// The type parameters a type member is declared with (`type Typeclass[T]` of a trait,
    /// seen as `C.this.Typeclass`), found in the prefix's class or one of its bases.
    pub(super) fn type_member_arity(&self, prefix: TypeId, name: Name) -> usize {
        self.type_member_alias(prefix, name).map_or(0, |a| self.syms.aliases[a.idx()].tparams.len())
    }

    /// The declaration of the type member `name` in the prefix's class or one of its bases, or
    /// in a class of its self type (`Existentials.this.Type` of `_: Types & Exprs =>`).
    pub(super) fn type_member_alias(&self, prefix: TypeId, name: Name) -> Option<AliasId> {
        let c = self.declaring_class(prefix, 0)?;
        let in_class = |k: ClassId| {
            let info = self.syms.class(k);
            std::iter::once(k).chain(info.base_types.iter().map(|&(b, _)| b)).find_map(|b| self.syms.class(b).type_aliases.get(&name).copied())
        };
        if let Some(a) = in_class(c) {
            return Some(a);
        }
        let mut parts = vec![self.syms.class(c).declared_self?];
        while let Some(t) = parts.pop() {
            match self.types.get(t) {
                Type::Class(k, _) => {
                    if let Some(a) = in_class(k) {
                        return Some(a);
                    }
                }
                Type::Inter(a, b) => parts.extend([a, b]),
                _ => {}
            }
        }
        None
    }

    /// Whether the abstract member `t` stands for (a `Member`, a `Decl`, applied or not) is still completing: its
    /// information then the provisional bounds (`typeSig`'s `dummyInfo1`, `TypeBounds.empty`), read without completing
    /// it again.
    pub(super) fn member_completing(&self, t: TypeId) -> bool {
        let alias = match self.types.get(t) {
            Type::Decl(a) => Some(a),
            Type::Member(prefix, name) => self.type_member_alias(prefix, name),
            Type::AppMember(m, _) => return self.member_completing(m),
            _ => None,
        };
        alias.is_some_and(|a| self.syms.alias(a).state() != Completion::Done)
    }

    /// The variances an abstract type constructor's parameters are declared with
    /// (`type Type[+A]` of cats' newtypes), by which its applications are compared.
    pub(super) fn member_variances(&self, m: TypeId) -> Vec<i8> {
        let alias = match self.types.get(m) {
            Type::Decl(a) => Some(a),
            Type::Member(prefix, name) => self.type_member_alias(prefix, name),
            _ => None,
        };
        alias.map_or(Vec::new(), |a| self.syms.aliases[a.idx()].tparams.iter().map(|&p| self.syms.tparam(p).variance).collect())
    }

    /// The class a prefix's type members are declared in: the class of `C.this` or `C[..]`,
    /// of a path's declared type (`P.F` for a parameter `P: Parallel[M]`), of a refinement's
    /// parent; read without completing anything.
    fn declaring_class(&self, prefix: TypeId, depth: u32) -> Option<ClassId> {
        if depth > 8 {
            return None;
        }
        match self.types.get(prefix) {
            Type::This(_) | Type::Class(..) | Type::Nested(..) => self.types.named_class(prefix),
            Type::Refined(base, _) => self.declaring_class(base, depth + 1),
            // The head of an alias's right-hand side names the class whatever the arguments.
            Type::Alias(a, _) if self.syms.alias(a).state() == Completion::Done => self.declaring_class(self.alias_body(a), depth + 1),
            Type::Term(s) | Type::Select(_, s) => {
                let ret = self.syms.sym(s).sig.as_ref()?.ret;
                self.declaring_class(ret, depth + 1)
            }
            // A path of a parameter's type (`q: Q` for `Q <: P`): the parameter's bound's class.
            Type::Param(p) => self.declaring_class(self.syms.tparam(p).upper, depth + 1),
            _ => None,
        }
    }

    /// A parameter written `F[_]`, or one bounded by a type lambda (`F <: [X] =>> Any`), takes
    /// type arguments.
    pub(super) fn param_arity(&self, p: TParamId) -> usize {
        let info = self.syms.tparam(p);
        match self.types.get(info.upper) {
            Type::Lambda(l, _) if info.arity == 0 => self.types.items(l).len(),
            _ => info.arity as usize,
        }
    }

    /// The numeric bound of an opaque type outside its scope (`opaque type Pos <: Int`), for
    /// the primitive operators.
    pub(super) fn numeric_bound(&mut self, t: TypeId) -> Option<TypeId> {
        self.opaque_bound(t).filter(|&b| self.is_numeric(b).is_some())
    }

    /// Outside its scope, an opaque type with a bound (`opaque type Name <: String`) is seen as
    /// that bound where the primitive operators are dispatched; its members and supertypes come
    /// through the bound's base types, or the bound itself where it is no class (`A & B`).
    pub(crate) fn opaque_bound(&mut self, t: TypeId) -> Option<TypeId> {
        let Type::Class(c, args) = self.types.get(t) else { return None };
        if self.syms.class(c).kind != ClassKind::Opaque || self.transparent.contains(&c) {
            return None;
        }
        // Another module's opaque type has its bound once its pickle is read.
        self.complete_class(c);
        let info = self.syms.class(c);
        let bound = *info.parents.first()?;
        let subst: Subst = info.tparams.iter().copied().zip(self.types.items(args).iter().copied()).collect();
        Some(self.types.subst(bound, &subst))
    }

    #[cold]
    fn resolve_literal_type(&mut self, e: ast::ExprId, span: Span) -> TypeId {
        let ast = self.cur_ast();
        let value = match ast.expr(e) {
            ast::Expr::IntLit(v) if v >= i32::MIN as i64 && v <= i32::MAX as i64 => LitVal::Int(v as i32),
            ast::Expr::IntLit(_) => {
                self.error_by(crate::source::Group::Parser, span, "number too large for Int; use an L suffix for Long");
                return ERROR;
            }
            // A literal of a type is read at once (`Parsers.literal`, `inTypeOrSingleton`): an integer's digits by
            // `intFromDigits`, signed, with no expected type (`val y: 0xffffffff` is the `Int` -1), out of its range the
            // reader's message.
            ast::Expr::Number(n) => {
                let (digits, radix) = self.number_digits(ast.number(n));
                match crate::digits::int_from_digits(&digits, radix) {
                    Ok(v) => LitVal::Int(v),
                    Err(err) => {
                        self.error_by(crate::source::Group::Parser, span, err.message());
                        return ERROR;
                    }
                }
            }
            ast::Expr::LongLit(v) => LitVal::Long(v),
            ast::Expr::DoubleLit(v) => LitVal::Double(v.to_bits()),
            // A literal type is never an untyped number (dotty's `Parsers.literal`, `inTypeOrSingleton`).
            ast::Expr::DecimalLit(s) => LitVal::Double(ast.str(s).parse::<f64>().unwrap_or(0.0).to_bits()),
            ast::Expr::FloatLit(v) => LitVal::Float(v.to_bits()),
            ast::Expr::CharLit(c) => LitVal::Char(c as u16),
            ast::Expr::BoolLit(b) => LitVal::Bool(b),
            ast::Expr::StringLit(s) => LitVal::Str(self.interner.intern(ast.str(s))),
            _ => return ERROR,
        };
        self.types.lit(value)
    }

    /// A member of a term path whose alias comes back to itself (`z.A` for a `z: X & Y` whose
    /// sides define `A` and `B` through each other), reported where the type is written.
    #[cold]
    fn report_recursion_at_use(&mut self, span: Span, prefix: TypeId, name: Name) {
        let member = self.types.mk(Type::Member(prefix, name));
        let msg = format!(
            "Recursion limit exceeded.\nMaybe there is an illegal cyclic reference?\nIf that's not the case, you could also try to increase the stacksize using the -Xss JVM option.\nA recurring operation is (inner to outer):\n\n  find-member {}",
            self.show(member)
        );
        self.error(span, msg);
    }

    /// `x.type`: the singleton type of the path; `Obj.type` is the type of the object.
    #[cold]
    fn singleton_type(&mut self, path: TyExprId, span: Span) -> TypeId {
        if let Some(this) = self.refinement_this(path) {
            return this;
        }
        let this_class = match self.cur_ast().ty(path) {
            TyExpr::Name(names::THIS) => self.this_class(),
            TyExpr::Select(k, names::THIS) => match self.cur_ast().ty(k) {
                TyExpr::Name(n) => self.qualified_this_class(n),
                _ => None,
            },
            _ => None,
        };
        if let Some(c) = this_class {
            self.complete_class(c);
            return self.this_prefix(c);
        }
        match self.type_path(path) {
            // The path is typed as an expression (`Typer.typedSingletonTypeTree`): its term's
            // signature is read, which completes it, as `checkStable` reads the info of the
            // `TermRef` (`Types.isStable`, `isStableMember`).
            Some(Ok(p)) if matches!(self.types.get(p), Type::Term(_) | Type::Select(..)) && self.reads_path_term(p) => {
                let (Type::Term(s) | Type::Select(_, s)) = self.types.get(p) else { return p };
                let point = self.path_point(path, span);
                match self.singleton_cycle(s, point) {
                    true => ERROR,
                    false => self.reading_singleton(s, point, |w| w.singleton_type_read(p)),
                }
            }
            // A local object stands for itself as its class type, as a top-level one does.
            Some(Ok(p)) => match self.types.get(p) {
                Type::Term(s) => match self.local_module_of_sym(s) {
                    Some(c) => self.object_ref(c),
                    None => p,
                },
                _ => p,
            },
            found => {
                let term = found.and_then(|r| r.err());
                // A def's path is typed as the others (`def a: b.type = b; def b: a.type = a`):
                // dotty reads its info, which closes a cycle of them.
                let point = self.path_point(path, span);
                if term.is_some_and(|s| self.singleton_cycle(s, point)) {
                    return ERROR;
                }
                let met = self.singleton_cycles_met;
                match term.and_then(|s| self.reading_singleton(s, point, |w| w.given_singleton(s, span))) {
                    Some(p) => p,
                    // The term's signature met a cycle, now or before, which is reported: dotty's
                    // `CyclicReference` comes before the path's stability is checked.
                    None if self.singleton_cycles_met != met || term.is_some_and(|s| self.syms.sym(s).sig.as_ref().is_some_and(|sig| sig.ret == ERROR)) => ERROR,
                    None => {
                        self.error(span, "a singleton type needs a val, a parameter or an object");
                        ERROR
                    }
                }
            }
        }
    }

    /// dotty's `CyclicReference` of a singleton type whose term's declared type is being resolved
    /// (`val a: b.type = b; val b: a.type = a`): dotty types the path to read its term's info,
    /// which completes the term's type in turn, and a term met again while its own type is
    /// resolved (`singleton_chain`) closes a cycle: "Cyclic reference involving val a", at the
    /// reference that closes it, the type there the error's. Whether it reported one.
    fn singleton_cycle(&mut self, s: SymId, span: Span) -> bool {
        let Some(i) = self.singleton_chain.iter().position(|&(c, _)| c == s) else { return false };
        self.singleton_cycles_met += 1;
        // Before the bodies a pass of teq's own began the cycle (a given index reads its givens'
        // types), where dotty's typer meets the members as its walk reaches them: the cycle is
        // kept, its members each with the reference from the one before it, and reported where
        // the bodies' walk first reads one of them (`first_cycle_read`).
        if !self.bodies_started {
            let mut members = vec![(s, Some((self.env.file, span)))];
            members.extend_from_slice(&self.singleton_chain[i + 1..]);
            let starter = self.singleton_chain[0].1;
            self.deferred_cycles.push(super::KeptCycle { members, starter });
            return true;
        }
        self.report_singleton_cycle(s, (self.env.file, span));
        true
    }

    /// "Cyclic reference involving val a" ("method a" for a def) at `place`, the reference to
    /// `first`, the member whose completion began first, that closes the cycle.
    fn report_singleton_cycle(&mut self, first: SymId, place: (FileId, Span)) {
        // Which member reports it is the member the walk met first, which several workers'
        // walks do not keep to: the build goes to one worker for the diagnostic.
        self.need_serial_for_diagnostics(|| format!("a cycle of singleton types ({})", self.name_str(self.syms.sym(first).name)));
        let kind = self.syms.sym(first).kind;
        let method = kind == SymKind::Def || (kind == SymKind::Given && self.is_given_with_clauses(first));
        let msg = format!("Cyclic reference involving {} {}", if method { "method" } else { "val" }, self.name_str(self.syms.sym(first).name));
        let file = std::mem::replace(&mut self.env.file, place.0);
        // Reported once: a retype of the file does not meet the cycle again.
        self.once(|w| w.error(place.1, msg));
        self.env.file = file;
    }

    /// The bodies' walk reads the signature of `sym`: where `sym` is a member of a cycle a pass
    /// before the bodies met (`deferred_cycles`), dotty's typer completes it first, and the cycle
    /// is reported naming it, at the reference to it from the member before it.
    #[cold]
    #[inline(never)]
    pub(super) fn first_cycle_read(&mut self, sym: SymId) {
        let Some(k) = self.deferred_cycles.iter().position(|c| c.members.iter().any(|&(m, _)| m == sym)) else { return };
        let cycle = self.deferred_cycles.remove(k);
        // The definition the walk is typing, the outermost member of the read's site: where the
        // pass's starter stands before it, dotty's walk reached the starter first and completed
        // the cycle from there, as the pass did.
        let reader = self.sites.owners.iter().find_map(|o| match *o {
            super::site::SiteOwner::Sym(s) => Some(s),
            _ => None,
        });
        let at = |w: &Self, s: SymId| (w.syms.sym(s).file.0, w.syms.sym(s).span.start);
        let walk = at(self, reader.unwrap_or(sym));
        let from_starter = cycle.starter.is_some_and(|(file, span)| (file.0, span.start) < walk);
        match cycle.members.iter().find(|&&(m, _)| m == sym).and_then(|&(_, link)| link) {
            Some(place) if !from_starter => self.report_singleton_cycle(sym, place),
            // The starter's way, or a completion that began otherwise than at a singleton type: the
            // cycle as the pass met it.
            _ => self.report_kept_cycle(&cycle),
        }
    }

    /// The kept cycle as the pass before the bodies met it: its first member, at the reference that
    /// closed it.
    fn report_kept_cycle(&mut self, cycle: &super::KeptCycle) {
        let (first, place) = cycle.members[0];
        self.report_singleton_cycle(first, place.expect("the reference that closes the cycle"));
    }

    /// The cycles the bodies' walk read no member of, reported as the pass before the bodies met
    /// them.
    pub(super) fn report_deferred_cycles(&mut self) {
        for cycle in std::mem::take(&mut self.deferred_cycles) {
            self.report_kept_cycle(&cycle);
        }
    }

    /// Where dotty places an error at a singleton type's path, the path's point: a selection's
    /// name (`A.x.type` at `x`), the start of any other (`span`, the singleton type's).
    fn path_point(&self, path: TyExprId, span: Span) -> Span {
        let ast = self.cur_ast();
        let TyExpr::Select(q, _) = ast.ty(path) else { return span };
        let from = ast.ty_end(q);
        if from == ast::NO_END {
            return span;
        }
        let text = self.source(self.env.file).text.as_bytes();
        let end = (span.end as usize).min(text.len());
        let mut at = (from as usize).min(end);
        // The spaces around the dot.
        while at < end && (text[at].is_ascii_whitespace() || text[at] == b'.') {
            at += 1;
        }
        Span::new(at as u32, span.end.max(at as u32))
    }

    /// Enters `sym`, whose declared type is about to be resolved, in `singleton_chain`, with the
    /// singleton type whose read began its completion (`singleton_read`).
    pub(super) fn enter_singleton_chain(&mut self, sym: SymId) {
        let link = self.singleton_read.take().filter(|&(s, ..)| s == sym).map(|(_, file, span)| (file, span));
        self.singleton_chain.push((sym, link));
    }

    /// `f` reading the signature of the term `s` of the singleton type at `span`.
    fn reading_singleton<R>(&mut self, s: SymId, span: Span, f: impl FnOnce(&mut Self) -> R) -> R {
        let saved = self.singleton_read.replace((s, self.env.file, span));
        let r = f(self);
        self.singleton_read = saved;
        r
    }

    /// Whether the path's term is a definition whose signature typing the path reads: a val, a
    /// given or a stable def, a parameter's own is known.
    fn reads_path_term(&self, p: TypeId) -> bool {
        let (Type::Term(s) | Type::Select(_, s)) = self.types.get(p) else { return false };
        matches!(self.syms.sym(s).kind, SymKind::Val | SymKind::Var | SymKind::Given | SymKind::Def) && self.syms.sym(s).def.is_some()
    }

    /// The singleton type of the path `p`, its term's signature read first.
    fn singleton_type_read(&mut self, p: TypeId) -> TypeId {
        let (Type::Term(s) | Type::Select(_, s)) = self.types.get(p) else { return p };
        self.sig_of(s);
        match self.types.get(p) {
            Type::Term(s) => match self.local_module_of_sym(s) {
                Some(c) => self.object_ref(c),
                None => p,
            },
            _ => p,
        }
    }

    /// `quotes.type` for a `def quotes(using q: Quotes): q.type`: dotc types the reference as
    /// its application to the given in scope, whose path is the singleton.
    fn given_singleton(&mut self, s: SymId, span: Span) -> Option<TypeId> {
        if self.syms.sym(s).kind != SymKind::Def {
            return None;
        }
        let sig = self.sig_arc(s);
        let [clause] = sig.clauses.as_slice() else { return None };
        let [param] = clause.params.as_slice() else { return None };
        if !clause.is_using || !sig.tparams.is_empty() || !matches!(self.types.get(sig.ret), Type::Term(p) if p == param.sym) {
            return None;
        }
        // A probe whose tree goes: its path, read before the retraction, is what is kept.
        let mark = self.attempt();
        let found = self.resolve_given_typed(param.ty, span);
        let path = found.and_then(|(te, _)| self.path_of(te));
        self.given_ambiguity = None;
        self.retract(mark);
        let path = path?;
        matches!(self.types.get(path), Type::Term(_) | Type::Select(..)).then_some(path)
    }

    /// The singleton type of the path a type expression names: a val, a parameter or an object,
    /// or a val selected from such a path (`c.x.type`). `Err` names the symbol that is no path
    /// (a def or a var), None what is no term at all, a package or an object among them.
    fn type_path(&mut self, q: TyExprId) -> Option<Result<TypeId, SymId>> {
        let ast = self.cur_ast();
        let via_ref = |t: &mut Self, r: TermRef| {
            if let TermRef::SelfAlias(_) = r {
                return t.path_of_ref(r).ok().map(Ok);
            }
            // A top-level case class's name as a path: its companion, made where a path names it as
            // where a value does (`materialized_companion`), `val T: p.T.type = p.T` of indigo's
            // package aliases.
            let r = match r {
                TermRef::Class(c) if t.syms.class(c).mods & ast::mods::CASE != 0 && matches!(t.syms.class(c).owner, Owner::Package(_)) => {
                    match t.materialized_companion(c).and_then(|m| t.syms.class(m).module_sym) {
                        Some(m) => TermRef::Global(m),
                        None => r,
                    }
                }
                _ => r,
            };
            let s = r.sym()?;
            Some(t.path_of_ref(r).map_err(|_| s))
        };
        if let Some(this) = self.refinement_this(q) {
            return Some(Ok(this));
        }
        match ast.ty(q) {
            TyExpr::Name(names::THIS) => {
                let c = self.this_class()?;
                self.complete_class(c);
                Some(Ok(self.inline_this_of(c).unwrap_or_else(|| self.this_prefix(c))))
            }
            TyExpr::Select(k, names::THIS) => {
                let TyExpr::Name(n) = ast.ty(k) else { return None };
                let c = self.qualified_this_class(n)?;
                self.complete_class(c);
                Some(Ok(self.inline_this_of(c).unwrap_or_else(|| self.this_prefix(c))))
            }
            TyExpr::Name(n) => {
                if !self.refine_scopes.is_empty() {
                    let span = ast.ty_spans[q.idx()];
                    if let Some(found) = self.refinement_term_member(n, span) {
                        return Some(found);
                    }
                }
                let r = self.lookup_term(n)?;
                via_ref(self, r)
            }
            TyExpr::Select(inner, n) => {
                if let Some(r) = self.resolve_type_path(q) {
                    if let Some(found) = via_ref(self, r) {
                        return Some(found);
                    }
                }
                let p = match self.type_path(inner)? {
                    Ok(p) => p,
                    Err(s) => return Some(Err(s)),
                };
                let under = self.widen_path(p);
                let (s, _) = self.find_member(under, n)?;
                // A stable def's signature is asked for before it is tested (`path_of_ref`): a
                // forwarder, whose signature a source has from its making and a library's
                // pickle gives with no body typed.
                if matches!(self.syms.sym(s), info if info.kind == SymKind::Def && info.stable) {
                    self.sig_of(s);
                }
                let info = self.syms.sym(s);
                Some(match info.kind {
                    // An enum's value is a stable val of its companion (`DesugarEnums`), read on
                    // the companion's path.
                    SymKind::Val | SymKind::Given | SymKind::EnumValue(_) if !info.by_name => Ok(self.types.mk(Type::Select(p, s))),
                    // An export's stable forwarder, a path as its member (`StableRealizable`).
                    SymKind::Def if info.stable && info.sig.as_ref().map_or(false, |sig| sig.clauses.is_empty() && sig.tparams.is_empty()) => Ok(self.types.mk(Type::Select(p, s))),
                    SymKind::Object(c) => Ok(self.types.class(c, &[])),
                    _ => Err(s),
                })
            }
            _ => None,
        }
    }

    // ---- completion ----

    pub fn make_tparams(&mut self, tps: &[ast::TypeParam]) -> Vec<(Name, TParamId)> {
        self.make_tparams_of(tps, true)
    }

    /// Whether the class `c` has no enclosing instance: a package's, a static object's or a
    /// block's, whose parameters' bounds read the same wherever the class is applied; an inner
    /// class's are seen from the application's prefix (`Checking.checkAppliedType`'s
    /// `paramInfoAsSeenFrom`).
    fn free_class(&self, c: ClassId) -> bool {
        let owner = self.syms.class(c).owner;
        matches!(owner, Owner::Local) || self.is_static_owner(owner)
    }

    /// The parameters `tps`, made; `own_kind`: whether a higher-kinded one has its clause's
    /// kind from the start whatever bound is written (a class without an enclosing instance,
    /// a method, an alias), or only where its bound is that kind and no more (an inner class,
    /// whose written bound is the application's prefix's to see and is held to it once it is
    /// resolved, not before).
    fn make_tparams_of(&mut self, tps: &[ast::TypeParam], own_kind: bool) -> Vec<(Name, TParamId)> {
        let ids: Vec<(Name, TParamId)> = tps
            .iter()
            .map(|tp| {
                let p = self.syms.new_tparam(tp.name, tp.variance);
                self.syms.tparams[p.idx()].arity = tp.arity;
                if !tp.hk_variances.is_empty() {
                    self.syms.tparams[p.idx()].hk_variances = tp.hk_variances.as_slice().into();
                }
                // The kind of the parameter's own clause (`F[G[_]]`'s `[G[_]] =>> Any`) names
                // nothing, so it is the parameter's from the start (`typeSig`'s
                // `boundsFromParams(tparamSyms, TypeBounds.empty)`), whether or not a bound is
                // written after it (`own_kind`; else only where the bound is that kind and no
                // more): the lambda the parser made over the clause, read for its parameters'
                // kinds alone. A written bound, and the bounds of the clause's own parameters,
                // wait for the classes they may name (`resolve_tparam_bounds_of`): an
                // argument's kind is read before then, in the class's parents and its own
                // constructor.
                if let Some(b) = tp.upper.filter(|&b| tp.arity > 0 && matches!(self.cur_ast().ty(b), TyExpr::Lambda(..)) && (own_kind || kind_only(self.cur_ast(), b))) {
                    let outer = std::mem::replace(&mut self.kind_only_bound, true);
                    let u = self.resolve_type(b);
                    self.kind_only_bound = outer;
                    self.syms.tparams[p.idx()].upper = u;
                }
                (tp.name, p)
            })
            .collect();
        if self.index.is_some() {
            self.index_tparams(tps, &ids);
        }
        ids
    }

    /// `opaque type Name <: String = String`: outside its scope the opaque type has the members
    /// and the supertypes of its bound, its base types, a class's copied, another bound's the
    /// classes it gives (`opaque_bound_bases`).
    fn set_opaque_bound(&mut self, c: ClassId, under: TypeId, bound: TypeId, span: Span) {
        if !self.is_sub(under, bound) {
            let msg = format!("the underlying type {} does not conform to the bound {}", self.show(under), self.show(bound));
            self.error_by(crate::source::Group::PostTyper, span, msg);
        }
        self.syms.class_mut(c).parents = vec![bound];
        let Type::Class(bc, bargs) = self.types.get(bound) else {
            let bases = self.opaque_bound_bases(bound);
            self.syms.class_mut(c).base_types.extend(bases);
            return;
        };
        self.complete_class(bc);
        let subst: Subst =
            self.syms.class(bc).tparams.iter().copied().zip(self.types.items(bargs).iter().copied()).collect();
        let inherited: Vec<(ClassId, TypeId)> = self.met_base_types(bc);
        for (x, xt) in inherited {
            let t = self.types.subst(xt, &subst);
            self.syms.class_mut(c).base_types.push((x, t));
        }
    }

    pub fn resolve_tparam_bounds(&mut self, tps: &[ast::TypeParam], ids: &[(Name, TParamId)]) {
        self.resolve_tparam_bounds_of(tps, ids, None, |_| true);
    }

    /// `class`: the class whose own type parameters these are, whose bounds are its primary constructor's (held to the
    /// variances a constructor of a class nested in a class sees where the resolver proves them, `resolve_clauses`).
    pub(super) fn resolve_tparam_bounds_of(&mut self, tps: &[ast::TypeParam], ids: &[(Name, TParamId)], class: Option<ClassId>, which: impl Fn(&ast::TypeParam) -> bool) {
        let held = class.filter(|&c| self.syms.class(c).mods & mods::PRIVATE_CTOR == 0).and_then(|c| Some((c, self.nested_ctor_visible(c)?)));
        let params = tps.iter().zip(ids).filter(|(tp, _)| which(tp));
        for (tp, &(_, id)) in params.clone() {
            // Each end with whether its written type is proved, the lower end held first (`TypeBounds` are folded so).
            let mut ends: [Option<(TypeId, bool)>; 2] = [None, None];
            for (bound, upper) in [(tp.upper, true), (tp.lower, false)] {
                let Some(b) = bound else { continue };
                // An upper bound is declared as a signature's type is: a `*:` chain stays the chain
                // it is spelled as, which scalac erases a parameter it bounds to (`Product`).
                let ((t, view), proved) = match &held {
                    Some(_) if upper => self.proving_written_type(b, |w| w.declared_view(b, |w| w.resolve_declared_type(b))),
                    Some(_) => self.proving_written_type(b, |w| (w.resolve_type(b), crate::tir::NO_TYPE)),
                    None if upper => (self.declared_view(b, |w| w.resolve_declared_type(b)), false),
                    None => ((self.resolve_type(b), crate::tir::NO_TYPE), false),
                };
                ends[usize::from(upper)] = Some((t, proved));
                let t = self.declared_chain(t, view);
                let through_alias = upper && matches!(self.cur_ast().ty(b), TyExpr::Apply(..)) && !self.applied_class_last;
                let info = &mut self.syms.tparams[id.idx()];
                if upper {
                    info.upper = t;
                    info.declared_upper = view;
                    info.upper_through_alias = through_alias;
                } else {
                    info.lower = t;
                }
            }
            if let Some((c, visible)) = &held {
                let (c, visible) = (*c, visible.clone());
                let (lo, hi) = (self.syms.tparam(id).lower, self.syms.tparam(id).upper);
                for (end, t, sign) in [(ends[0], lo, 1), (ends[1], hi, -1)] {
                    if !end.is_some_and(|(_, proved)| proved) {
                        continue;
                    }
                    if let Some((p, required)) = self.nested_ctor_violation(c, &visible, t, sign) {
                        let text = self.bounds_text(lo, hi);
                        let what = format!("type {}", self.name_str(tp.name));
                        let file = self.env.file;
                        self.report_constructor_variance(p, required, &format!(" {}", text.trim_start()), file, tp.span, &what);
                        break;
                    }
                }
            }
            // An annotated clause with no bound: the lambda made of it for the record, resolved for its binders'
            // annotations alone, where the parameter's bounds would be (its completer's `completerTypeParams`).
            if tp.arity > 0 && !self.cur_ast().notes.hk_param_clauses.is_empty() {
                if let Some(&(_, clause)) = self.cur_ast().notes.hk_param_clauses.iter().find(|&&(at, _)| at == tp.span.start) {
                    self.resolve_type(clause);
                }
            }
        }
        // A bound may refer forward to another parameter in the clause (Namer.scala 1137-1141).
        for (tp, &(_, id)) in params {
            if tp.upper.is_none() && tp.lower.is_none() {
                continue;
            }
            let info = self.syms.tparam(id);
            if let Err(msg) = self.check_non_cyclic(id, info.lower, info.upper) {
                self.error_by(crate::source::Group::Typer, tp.span, msg);
                let info = &mut self.syms.tparams[id.idx()];
                info.lower = ERROR;
                info.upper = ERROR;
                info.declared_upper = crate::tir::NO_TYPE;
                info.upper_through_alias = false;
            }
        }
    }

    /// Resolves parameter clauses. `existing` holds pre-created symbols (constructor params);
    /// context bounds become a trailing using clause.
    /// The type alias the type `id` is written as, applied or annotated (`Count`, `F[Int]`,
    /// `Count @unchecked`), where it resolves to the class `class_name`: dotty's `typeSymbol` of it
    /// is the alias, whatever class it expands to. A name that is the class's own names the class,
    /// and is not looked up again.
    fn written_alias(&mut self, id: TyExprId, class_name: Name) -> Option<AliasId> {
        let ast = self.cur_ast();
        let span = ast.ty_spans[id.idx()];
        let found = match ast.ty(id) {
            TyExpr::Name(n) | TyExpr::Select(_, n) if n == class_name => None,
            TyExpr::Name(n) => self.lookup_type_at(n, span),
            TyExpr::Select(q, n) => self.lookup_type_in_path(q, n),
            TyExpr::Apply(f, _) | TyExpr::Unchecked(f) | TyExpr::UncheckedVariance(f) | TyExpr::Annotated(f, _) => return self.written_alias(f, class_name),
            _ => None,
        };
        match found {
            Some(TypeRef::Alias(a)) => Some(a),
            _ => None,
        }
    }

    /// `f`, the resolution of the written type `root`, with whether the resolver proved it names classes and type
    /// parameters alone through structural forms (`WrittenProof`): every node of the tree approved by the arm that read
    /// it. A proof under way (a class completed while another's parameter is resolved) is set aside and restored.
    fn proving_written_type<R>(&mut self, root: TyExprId, f: impl FnOnce(&mut Self) -> R) -> (R, bool) {
        let span = self.cur_ast().ty_spans[root.idx()];
        let outer = WRITTEN_PROOF.with(|p| p.borrow_mut().replace(WrittenProof { file: self.env.file, span, approved: Vec::new() }));
        let was = PROVING.replace(true);
        let r = f(self);
        let proof = WRITTEN_PROOF.with(|p| std::mem::replace(&mut *p.borrow_mut(), outer));
        PROVING.set(was);
        let mut nodes = Vec::new();
        let proved = proof.is_some_and(|proof| written_tree_nodes(self.cur_ast(), root, &mut nodes) && nodes.iter().all(|n| proof.approved.contains(n)));
        (r, proved)
    }

    fn prove_node(&self, id: TyExprId, span: Span) {
        let file = self.env.file;
        WRITTEN_PROOF.with(|p| {
            if let Some(proof) = p.borrow_mut().as_mut() {
                if proof.file == file && proof.span.start <= span.start && span.end <= proof.span.end {
                    proof.approved.push(id);
                }
            }
        });
    }

    /// A parameter of a constructor of the class `c` nested in a class whose resolved type `t` is proved: held to the
    /// variances the constructor sees (`VarianceChecker`; the reference checks it after the typer, PostTyper's group).
    fn hold_ctor_param_variance(&mut self, c: ClassId, visible: &[TParamId], t: TypeId, name: Name, span: Span) {
        if let Some((p, required)) = self.nested_ctor_violation(c, visible, t, -1) {
            let shown = self.show(t);
            let what = format!("parameter {}", self.name_str(name));
            let file = self.env.file;
            self.report_constructor_variance(p, required, &shown, file, span, &what);
        }
    }

    pub fn resolve_clauses(
        &mut self,
        clauses: &[ast::ParamClause],
        existing: Option<Vec<Vec<SymId>>>,
        tps: &[ast::TypeParam],
        ids: &[(Name, TParamId)],
        class_owner: Option<ClassId>,
        ctor_of: Option<ClassId>,
    ) -> Vec<ClauseSig> {
        let file = self.env.file;
        let ast = self.cur_ast();
        // A constructor of a class nested in a class: each parameter's written type the resolver proves is held to the
        // variances the constructor sees; one not proved is not held (no refusal where the proof fails).
        let held = ctor_of.and_then(|c| Some((c, self.nested_ctor_visible(c)?)));
        let mut out = Vec::with_capacity(clauses.len() + 1);
        for (ci, clause) in clauses.iter().enumerate() {
            let mut sig = ClauseSig { params: Vec::with_capacity(clause.params.len()), is_using: clause.is_using, is_implicit: clause.is_implicit };
            for (pi, p) in clause.params.iter().enumerate() {
                let repeated = matches!(ast.ty(p.ty), TyExpr::Repeated(_));
                let by_name = match ast.ty(p.ty) {
                    TyExpr::Repeated(inner) => matches!(ast.ty(inner), TyExpr::ByName(_)),
                    other => matches!(other, TyExpr::ByName(_)),
                };
                let ((resolved, declared), proved) = match &held {
                    Some(_) => self.proving_written_type(p.ty, |w| w.declared_view(p.ty, |w| w.resolve_type(p.ty))),
                    None => (self.declared_view(p.ty, |w| w.resolve_type(p.ty)), false),
                };
                if let (Some((c, visible)), true) = (&held, proved) {
                    let (c, visible) = (*c, visible.clone());
                    self.hold_ctor_param_variance(c, &visible, resolved, p.name, p.span);
                }
                let resolved = self.declared_chain(resolved, declared);
                let spelled = self.spelled_cons(p.ty, resolved);
                // A tuple parameter spelled as a `*:` chain is the chain to its body and its
                // callers, as scalac has it: a selection of its tuple class's members casts it
                // to that class (`apply_member`, `Typer.trySmallGenericTuple`); an array of
                // tuples is `Product[]` where the chain is `Product`.
                let ty = spelled.unwrap_or(resolved);
                let local_ty = if repeated {
                    match self.seq_class() {
                        Some(seq) => self.applied_class(seq, &[ty]),
                        None => ERROR,
                    }
                } else {
                    ty
                };
                let taken = out.iter().chain([&sig]).any(|c: &ClauseSig| c.params.iter().any(|q| q.name == p.name));
                if taken && existing.is_none() {
                    let n = self.name_str(p.name);
                    self.error(p.span, format!("{} is already defined as parameter {}", n, n));
                }
                let sym = match &existing {
                    Some(syms) => syms[ci][pi],
                    None => {
                        let sym = self.syms.new_sym(p.name, SymKind::Param, p.mods, Owner::Local, file, None, p.span);
                        if self.index.is_some() {
                            self.index_param(sym);
                        }
                        sym
                    }
                };
                // A case class's field whose type names an alias of a primitive class
                // (`SymInfo::declared_alias`), which its equality orders.
                let primitive = match (ci, class_owner) {
                    (0, Some(c)) if self.syms.class(c).mods & mods::CASE != 0 => match self.types.get(ty) {
                        Type::Class(k, _) if self.syms.class(k).kind == ClassKind::Builtin => Some(self.syms.class(k).name),
                        _ => None,
                    },
                    _ => None,
                };
                let declared_alias = primitive.and_then(|k| self.written_alias(p.ty, k));
                {
                    // Its reference is the `TermRef`, which carries no annotation of its type.
                    let local_ty = self.types.unannotated(local_ty);
                    let mut s = self.syms.sym_mut(sym);
                    s.sig = Some(Arc::new(MethodSig { declared, ..MethodSig::value(local_ty) }));
                    s.state().set(Completion::Done);
                    s.by_name = by_name;
                    s.set_declared_alias(declared_alias);
                }
                // Later parameters and the result type can name it (`y: x.type`), and a using
                // parameter is the given of `quotes.type` there.
                self.bind_local(p.name, sym);
                if clause.is_using {
                    self.bind_given(sym);
                }
                let ty = spelled.unwrap_or(ty);
                sig.params.push(ParamSig {
                    name: p.name,
                    ty,
                    by_name,
                    repeated,
                    has_default: p.default.is_some() || p.kept_default,
                    sym,
                });
            }
            out.push(sig);
        }
        // `Desugar.elimContextBounds`: the evidence is a using clause from 3.6, an implicit one before
        // (the unit's version), unless it joins the trailing clause of either kind.
        let implicit = !ast.source_version.is_at_least(crate::source_version::SourceVersion::V3_6);
        let mut evidence = ClauseSig { params: Vec::new(), is_using: true, is_implicit: implicit };
        for (index, (tp, &(_, id))) in tps.iter().zip(ids).enumerate() {
            for (i, &bound) in tp.context_bounds.iter().enumerate() {
                let ctor = self.resolve_type_ctor(bound);
                let arg = self.types.param(id);
                let ty = self.applied_ctor(ctor, &[arg]);
                if ty == ERROR && ctor != ERROR {
                    self.error(tp.span, "a context bound needs a type constructor with one parameter");
                }
                // A tag that is erased here is no parameter: a call finds it and drops it.
                if let Some(tags) = self.erased_tags.filter(|_| index < 32) {
                    if self.is_class_tag(ty) {
                        self.erased_tags = Some(tags | 1 << index);
                        continue;
                    }
                }
                // scalac's `evidence$1`, `evidence$2`, ... numbered within the definition: `ContextBoundParamName`, a
                // derived name no written identifier equals (`Interner::unique`).
                let written = tp.evidence_names.get(i).copied().filter(|&n| n != names::EMPTY);
                let name = match written {
                    Some(written) => written,
                    None => {
                        let n = evidence.params.len() + 1;
                        self.interner.unique("evidence$", n as u32)
                    }
                };
                let (kind, owner, m) = match class_owner {
                    Some(c) => (SymKind::Val, Owner::Class(c), mods::PRIVATE),
                    None => (SymKind::Param, Owner::Local, 0),
                };
                let sym = self.syms.new_sym(name, kind, m, owner, file, None, tp.span);
                {
                    let mut s = self.syms.sym_mut(sym);
                    s.sig = Some(Arc::new(MethodSig::value(ty)));
                    s.state().set(Completion::Done);
                }
                if written.is_none() {
                    self.syms.context_bounds.insert(sym, ());
                }
                if let Some(c) = class_owner {
                    self.syms.add_member(c, sym);
                    self.syms.class_mut(c).givens.push(sym);
                }
                evidence.params.push(ParamSig {
                    name,
                    ty,
                    by_name: false,
                    repeated: false,
                    has_default: false,
                    sym,
                });
            }
        }
        // The evidence joins a trailing using clause, in front of its parameters.
        match out.last_mut() {
            Some(last) if last.is_using && !evidence.params.is_empty() => {
                evidence.params.append(&mut last.params);
                last.params = evidence.params;
            }
            _ if !evidence.params.is_empty() => out.push(evidence),
            _ => {}
        }
        out
    }

    pub fn complete_alias(&mut self, a: AliasId) {
        let state = self.syms.alias(a).state().get();
        if state == Completion::Done {
            // A read of a completion is a demand of the one in progress (`demand_alias_read`).
            if self.inlining.notes_demands() {
                self.demand_alias_read(a);
            }
            return;
        }
        // A suspended completion suspends each reader's unit, as a `SuspendCompleter` does
        // (`Namer.Completer.complete`), a type completer's too.
        if state == Completion::Suspended {
            return self.read_suspended_alias(a);
        }
        if state == Completion::InProgress && !self.syms.alias(a).state().mine() {
            self.wait_cell(crate::shared::CellKey::new(super::check::CELL_ALIAS, a.0), |w| w.syms.alias(a).state().get().is_complete());
            return self.alias_read_done(a);
        }
        let p = self.phase(super::profile::Phase::Alias);
        self.completing += 1;
        // A shared alias is every worker's: completed under the loader's lock.
        let complete = |t: &mut Self| {
            let outer = if t.deps.is_some() { Some(t.deps_enter_alias(a)) } else { None };
            if t.forked && a.0 < crate::arena::LOCAL_BASE {
                t.with_loader_for(crate::measure::Hold::AliasCompletion, |w| w.complete_alias_now(a))
            } else {
                t.complete_alias_now(a)
            }
            if let Some(outer) = outer {
                t.deps_leave(outer);
            }
        };
        if self.made_in_block(self.syms.aliases[a.idx()].owner) {
            complete(self);
        } else {
            self.once(|t| complete(t));
        }
        self.leave_completion();
        self.phase_end(p);
        self.outermost_completion_done();
        self.alias_read_done(a);
    }

    /// A read of the alias `a` once its completion is over, whoever completed it: a demand of the
    /// completion in progress, or the reader's suspension where it was suspended.
    pub(super) fn alias_read_done(&mut self, a: AliasId) {
        if self.syms.alias(a).state() == Completion::Suspended {
            return self.read_suspended_alias(a);
        }
        if self.inlining.notes_demands() {
            self.demand_alias_read(a);
        }
    }

    /// A read of the alias `a`, whose completion met a macro of the run at typing time: the
    /// reader depends on what it reported before, and the reader's unit suspends
    /// (`read_suspended`).
    #[cold]
    pub(super) fn read_suspended_alias(&mut self, a: AliasId) {
        if self.inlining.notes_demands() {
            self.demand_alias_read(a);
        }
        self.read_suspended();
    }

    /// The completion of the alias `a` (`DiagOwner`, at its definition): a program member's.
    pub(super) fn alias_owner(&self, a: AliasId) -> Option<crate::source::DiagOwner> {
        let info = self.syms.alias(a);
        let d = info.def?;
        if info.owner == Owner::Local || !self.program_file(info.file) {
            return None;
        }
        Some(crate::source::DiagOwner::new(info.file, self.ast(info.file).def(d).span.start))
    }

    /// A read of the alias `a`: where its completion recorded a demand or a report
    /// (`AliasInfo::completion_noted`), the completion in progress demanded it, as for a
    /// signature (`demand_sig_read`).
    #[inline]
    pub(super) fn demand_alias_read(&mut self, a: AliasId) {
        if !self.syms.alias(a).completion_noted || self.diags.owner.is_none() {
            return;
        }
        if let Some(to) = self.alias_owner(a) {
            self.note_demand(self.diags.owner, to);
        }
    }

    fn complete_alias_now(&mut self, a: AliasId) {
        let (state, file, def_id, owner) = {
            let i = self.syms.alias(a);
            (i.state().get(), i.file, i.def, i.owner)
        };
        // A member's completion completes its owner first where the owner is a type not yet
        // being completed (`TypeDefCompleter.needsCompletion`); a program class is complete
        // already (`complete_program`).
        if let (Completion::NotStarted, Owner::Class(c)) = (state, owner) {
            if self.syms.class(c).state() == Completion::NotStarted {
                self.complete_class(c);
                if self.syms.alias(a).state() != Completion::NotStarted {
                    return;
                }
            }
        }
        match state {
            Completion::Done | Completion::Suspended => return,
            Completion::InProgress => {
                let span = def_id.map_or(Span::default(), |d| self.ast(file).def(d).span);
                let name = self.name_str(self.syms.aliases[a.idx()].name);
                let msg = format!("illegal cyclic type reference: alias {} of type {} refers back to the type itself", name, name);
                self.diags.error(file, span, msg);
                self.syms.alias(a).state().set(Completion::Done);
                return;
            }
            Completion::NotStarted => {}
        }
        self.syms.alias(a).state().set(Completion::InProgress);
        if self.forked {
            self.hold_ordered_alias(a);
        }
        let Some(def_id) = def_id else {
            self.complete_loaded_alias(a);
            return;
        };
        let def = self.ast(file).def(def_id);
        let DefKind::TypeAlias { tparams, rhs, lower, upper } = &def.kind else { return };
        // A block's alias is completed in its own context, whichever statement names it first:
        // the block's frames and the imports before its statement (`Namer.indexExpanded`).
        if owner == Owner::Local {
            self.dump_door("alias", super::context::Entered::Alias(a));
            let env = self.local_alias_env(a);
            let (ids, ty, bounds) = match env {
                Some(env) => self.with_env(env, |t| t.resolve_alias_def(a, tparams, *rhs, *lower, *upper)),
                None => {
                    let depth = self.env.frames.len();
                    let r = self.resolve_alias_def(a, tparams, *rhs, *lower, *upper);
                    self.env.frames.truncate(depth);
                    r
                }
            };
            self.finish_alias(a, ids, ty, bounds);
            return;
        }
        // What the completion reports and demands is the alias's own (`alias_owner`), and a
        // suspension met in it suspends the alias (`finish_alias`).
        let alias_owner = self.alias_owner(a);
        let outer_owner = alias_owner.map(|o| self.enter_owner(o));
        let marks = (self.inlining.demands.len(), self.diags.items.len(), self.inlining.typing_suspensions);
        let env = self.env_at(file, owner, def.span.start);
        self.dump_door("alias", super::context::Entered::Alias(a));
        // In the alias's own place, whatever named it first (`where_made`).
        let (ids, ty, bounds) = self.where_made("alias", super::context::Entered::Alias(a), |t| t.with_env(env, |t| t.resolve_alias_def(a, tparams, *rhs, *lower, *upper)));
        // The override mark, read in the alias's own environment (`AliasInfo::unchecked_override`).
        if matches!(owner, Owner::Class(_)) && !def.annots.is_empty() {
            let env = self.env_at(file, owner, def.span.start);
            let marked = self.with_env(env, |t| t.marked_by_annotation(file, def_id));
            self.syms.alias_mut(a).unchecked_override = marked;
        }
        let mut noted = false;
        if let Some(outer) = outer_owner {
            noted = self.inlining.demands.len() > marks.0 || self.diags.items.len() > marks.1;
            self.leave_owner(outer, false);
        }
        if noted {
            self.syms.alias_mut(a).completion_noted = true;
        }
        if self.inlining.typing_suspensions != marks.2 {
            return self.suspend_alias(a, ids);
        }
        self.finish_alias(a, ids, ty, bounds);
    }

    /// The alias `a`'s completion met a macro of the run at typing time, or read a completion
    /// suspended by one: it stands for no type, and each reader's unit suspends
    /// (`read_suspended_alias`), as dotty's `SuspendCompleter` in place of the type completer.
    #[cold]
    fn suspend_alias(&mut self, a: AliasId, ids: Vec<(Name, TParamId)>) {
        let mut info = self.syms.alias_mut(a);
        info.tparams = ids.iter().map(|&(_, p)| p).collect();
        info.rhs = ERROR;
        info.state().set(Completion::Suspended);
    }

    /// `TEQ_ALIAS_ORDER`'s readers' side: a worker asking for the member while it is unstarted
    /// waits until another worker claims it, unless it is the first to ask or holds the loader's
    /// lock, which the claimant needs; one that finds another worker's claim tells the holder.
    #[cold]
    #[inline(never)]
    pub(super) fn order_alias_readers(&self, a: AliasId) {
        let Some(order) = alias_order().filter(|o| self.name_str(self.syms.aliases[a.idx()].name) == o.name) else { return };
        if self.syms.alias(a).state() == Completion::NotStarted {
            if !order.first.swap(true, std::sync::atomic::Ordering::AcqRel) || crate::shared::lock_depth() > 0 {
                return;
            }
            ordered_wait(|| self.syms.alias(a).state() != Completion::NotStarted);
        }
        let state = self.syms.alias(a).state();
        if state == Completion::InProgress && !state.mine() {
            order.met.store(true, std::sync::atomic::Ordering::Release);
        }
    }

    /// `TEQ_ALIAS_ORDER`'s holder's side: the member just claimed stays in progress until
    /// another worker has met it so, and half a second more, for what that worker reads of the
    /// member after its first look (the bound a check asks for after the type is resolved).
    #[cold]
    #[inline(never)]
    fn hold_ordered_alias(&self, a: AliasId) {
        if let Some(order) = alias_order().filter(|o| self.name_str(self.syms.aliases[a.idx()].name) == o.name) {
            ordered_wait(|| order.met.load(std::sync::atomic::Ordering::Acquire));
            std::thread::sleep(std::time::Duration::from_millis(500));
        }
    }

    /// The environment of the deferred alias `a`'s definition: its block's frames as they stand
    /// (every definition of the block is entered before its statements are typed), the imports
    /// of the enclosing scopes and the block's own before the alias's statement; those the typing
    /// has not reached yet are resolved for it, quietly (their statement enters them). None where
    /// the alias's block is not being typed.
    fn local_alias_env(&mut self, a: AliasId) -> Option<Env> {
        let (b, at) = self.local_blocks.iter().rev().find_map(|b| b.alias_sites.iter().find(|&&(x, _)| x == a).map(|&(_, at)| (b, at)))?;
        let b = LocalBlock { file: b.file, stmts: b.stmts, frame_depth: b.frame_depth, imports_scope: b.imports_scope, next: b.next, standing: None, alias_sites: Vec::new() };
        let frame_depth = b.frame_depth;
        if self.env.frames.len() < frame_depth {
            return None;
        }
        let frames = self.env.frames[..frame_depth].to_vec();
        let mut imports: Vec<ResolvedImport> = self.env.imports.iter().copied().filter(|i| (i.depth as usize) <= frame_depth).collect();
        let ast = self.ast(b.file);
        let pending: Vec<u32> = ast.stmt_list(b.stmts)[b.next.min(at)..at].iter().filter_map(|s| match s {
            ast::Stmt::Import(i) => Some(*i),
            _ => None,
        }).collect();
        if !pending.is_empty() {
            let mode = std::mem::take(&mut self.unused.mode);
            let index = self.index.take();
            let scope = b.imports_scope.min(imports.len());
            let mut env = Env { file: b.file, frames: frames.clone(), imports: imports.clone(), import_limit: None, visible_imports: None };
            for i in pending {
                let clauses = self.ast(b.file).import_stmt(i);
                let resolved: Vec<ResolvedImport> = self.with_env(env.clone(), |t| clauses.iter().filter_map(|imp| t.resolve_import(imp, clauses)).collect());
                for imp in resolved {
                    env.frames.truncate(frame_depth);
                    env.push_import(scope, imp);
                }
            }
            self.unused.mode = mode;
            self.index = index;
            imports = env.imports;
        }
        Some(Env { file: b.file, frames, imports, import_limit: None, visible_imports: None })
    }

    /// A type alias local to a block, entered in the block's scope where the block's definitions
    /// are and completed where it stands, under the imports before it (`Namer.index`, whose
    /// completers keep the import context of their definition): its right-hand side is resolved
    /// by `complete_local_alias` at its statement, or by `complete_alias` where it is named first.
    pub(super) fn declare_local_alias(&mut self, file: FileId, d: ast::DefId) {
        let def = self.ast(file).def(d);
        let DefKind::TypeAlias { rhs, .. } = &def.kind else { return };
        if rhs.is_none() {
            self.error_by(crate::source::Group::Own, def.span, "only classes can have declared but undefined members");
            return;
        }
        let a = AliasId(self.syms.aliases.len() as u32);
        self.syms.aliases.push(AliasInfo { upper_through_alias: false, unchecked_override: false,
            name: def.name,
            owner: Owner::Local,
            file,
            def: Some(d),
            tparams: Vec::new(),
            rhs: ERROR,
            bounds: None,
            deprecated: def.mods & crate::ast::mods::DEPRECATED != 0,
            js: false,
            declared_rhs: crate::tir::NO_TYPE,
            exported: false,
            completion_noted: false,
        });
        self.syms.alias_cells.set(a.0, Completion::NotStarted);
        if let Some(b) = self.local_blocks.last() {
            let at = self.ast(file).stmt_list(b.stmts).iter().position(|s| matches!(s, ast::Stmt::Def(x) if *x == d)).unwrap_or(b.next);
            if let Some(b) = self.local_blocks.last_mut() {
                b.alias_sites.push((a, at));
            }
        }
        if let Some(Frame::Locals { aliases, .. }) = self.env.frames.last_mut() {
            aliases.push((def.name, a));
        }
    }

    /// The alias the block being typed entered for its definition `d`, one with a right-hand
    /// side.
    pub(super) fn block_alias_of(&self, d: ast::DefId) -> Option<AliasId> {
        let Some(Frame::Locals { aliases, .. }) = self.env.frames.last() else { return None };
        aliases.iter().rev().map(|&(_, a)| a).find(|&a| self.syms.aliases[a.idx()].def == Some(d) && self.syms.aliases[a.idx()].rhs != ERROR)
    }

    /// The block's alias of the definition `d` (`declare_local_alias`), completed at its
    /// statement.
    pub(super) fn complete_local_alias(&mut self, d: ast::DefId) {
        let name = self.cur_ast().def(d).name;
        let found = match self.env.frames.last() {
            Some(Frame::Locals { aliases, .. }) => aliases.iter().rev().find(|&&(n, a)| n == name && self.syms.aliases[a.idx()].def == Some(d)).map(|&(_, a)| a),
            _ => None,
        };
        if let Some(a) = found {
            self.complete_alias(a);
            // Its right-hand side is a type tree of the block (`InlineDefinition::type_trees`).
            if self.notes_type_trees() {
                let rhs = self.syms.aliases[a.idx()].rhs;
                self.note_pending_tree(rhs);
            }
        }
    }

    /// A type alias local to a block, resolved where it stands and bound in the block's scope.
    pub(super) fn enter_local_alias(&mut self, file: FileId, d: ast::DefId) {
        let def = self.ast(file).def(d);
        let DefKind::TypeAlias { tparams, rhs, lower, upper } = &def.kind else { return };
        if rhs.is_none() {
            self.error_by(crate::source::Group::Own, def.span, "only classes can have declared but undefined members");
            return;
        }
        let a = AliasId(self.syms.aliases.len() as u32);
        self.syms.aliases.push(AliasInfo { upper_through_alias: false, unchecked_override: false,
            name: def.name,
            owner: Owner::Local,
            file,
            def: Some(d),
            tparams: Vec::new(),
            rhs: ERROR,
            bounds: None,
            deprecated: def.mods & crate::ast::mods::DEPRECATED != 0,
            js: false,
            declared_rhs: crate::tir::NO_TYPE,
            exported: false,
            completion_noted: false,
        });
        self.syms.alias_cells.set(a.0, Completion::InProgress);
        let depth = self.env.frames.len();
        let (ids, ty, bounds) = self.resolve_alias_def(a, tparams, *rhs, *lower, *upper);
        self.env.frames.truncate(depth);
        self.finish_alias(a, ids, ty, bounds);
        if let Some(Frame::Locals { aliases, .. }) = self.env.frames.last_mut() {
            aliases.push((def.name, a));
        }
        if self.notes_type_trees() {
            let rhs = self.syms.aliases[a.idx()].rhs;
            self.note_pending_tree(rhs);
        }
    }

    fn resolve_alias_def(
        &mut self,
        a: AliasId,
        tparams: &[ast::TypeParam],
        rhs: Option<TyExprId>,
        lower: Option<TyExprId>,
        upper: Option<TyExprId>,
    ) -> (Vec<(Name, TParamId)>, TypeId, Option<(TypeId, TypeId)>) {
        let t = self;
        {
            let ids = t.make_tparams(tparams);
            // A match type names the alias itself in its cases, by these parameters.
            t.syms.aliases[a.idx()].tparams = ids.iter().map(|&(_, p)| p).collect();
            let below = t.env.frames.len();
            t.env.frames.push(Frame::Locals { names: Vec::new(), tparams: ids.clone(), givens: Vec::new(), classes: Vec::new(), aliases: Vec::new(), owner: t.sites.owners.len() as u32 });
            t.resolve_tparam_bounds(tparams, &ids);
            // Its right side and bounds are typed in the alias's own context, which owns a lambda's binders there.
            let type_def = t.type_def_frames.replace(below);
            let over = |t: &mut Self, ty: TypeId| {
                if ids.is_empty() || t.types.canonical(ty) == ANY || t.types.canonical(ty) == NOTHING {
                    return ty;
                }
                let ps: Vec<TypeId> = ids.iter().map(|&(_, p)| t.types.param(p)).collect();
                let l = t.types.list(&ps);
                t.types.mk(Type::Lambda(l, ty))
            };
            let resolved = match rhs {
                Some(rhs) => {
                    // Read off the right side as written, which its resolved Scala type no longer
                    // tells (`js.Array[Int]` is `Array[Int]`).
                    let js = t.written_js_alias(rhs);
                    t.syms.aliases[a.idx()].js = js;
                    let declared = match (upper, t.cur_ast().ty(rhs)) {
                        (Some(u), TyExpr::Match(..)) => {
                            let outer = t.unchecked_top.replace(u);
                            let b = t.resolve_type(u);
                            t.unchecked_top = outer;
                            Some(b)
                        }
                        _ => None,
                    };
                    t.match_pt = declared;
                    let (mut ty, view) = t.declared_view(rhs, |w| w.resolve_type_ctor(rhs));
                    t.match_pt = None;
                    t.syms.aliases[a.idx()].declared_rhs = view;
                    if let (Some(u), Type::Match(scrut, m)) = (upper, t.types.get(ty)) {
                        let bound = declared.unwrap_or_else(|| {
                            let outer = t.unchecked_top.replace(u);
                            let b = t.resolve_type(u);
                            t.unchecked_top = outer;
                            b
                        });
                        let cases = t.types.match_info(m).cases.to_vec();
                        ty = t.types.match_type(scrut, &cases, bound);
                    }
                    (ids, ty, None)
                }
                None => {
                    let lo = lower.map_or(NOTHING, |b| t.resolve_type(b));
                    // An abstract member's upper bound with its declared view, which its erasure
                    // reads as dotty's `checkedSuperType` does (`AliasInfo::declared_rhs`).
                    let (hi, view) = match upper {
                        Some(b) => t.declared_view(b, |w| w.resolve_type(b)),
                        None => (ANY, crate::tir::NO_TYPE),
                    };
                    t.syms.aliases[a.idx()].upper_through_alias = upper.is_some_and(|b| matches!(t.cur_ast().ty(b), TyExpr::Apply(..))) && !t.applied_class_last;
                    if ids.is_empty() {
                        t.syms.aliases[a.idx()].declared_rhs = view;
                    }
                    let (lo, hi) = (over(t, lo), over(t, hi));
                    (ids, ERROR, Some((lo, hi)))
                }
            };
            t.type_def_frames = type_def;
            resolved
        }
    }

    fn finish_alias(&mut self, a: AliasId, ids: Vec<(Name, TParamId)>, ty: TypeId, bounds: Option<(TypeId, TypeId)>) {
        let mut info = self.syms.alias_mut(a);
        info.tparams = ids.iter().map(|&(_, p)| p).collect();
        info.rhs = ty;
        info.bounds = bounds;
        info.state().set(Completion::Done);
        if bounds.is_some() {
            self.check_member_cycle(a);
        }
    }

    /// `type T <: T`, or through other members: scalac's illegal cyclic reference. The bound
    /// is dropped so that nothing follows it again.
    #[cold]
    fn check_member_cycle(&mut self, a: AliasId) {
        let (file, def_id, name, bounds) = {
            let i = &self.syms.aliases[a.idx()];
            (i.file, i.def, i.name, i.bounds)
        };
        let Some((_, upper)) = bounds else { return };
        let Some(def_id) = def_id else { return };
        // Only the bounds followed count against the budget; the parts of an intersection, a
        // union or a refinement are the bound's own structure.
        let mut pending = vec![upper];
        let mut links = 0;
        while let Some(t) = pending.pop() {
            let (prefix, n) = match self.types.get(t) {
                Type::Member(p, n) => (Some(p), n),
                Type::Decl(b) if b == a => (None, name),
                Type::Decl(_) if links >= 32 => continue,
                Type::Decl(b) => {
                    links += 1;
                    self.complete_alias(b);
                    if let Some((_, hi)) = self.syms.aliases[b.idx()].bounds {
                        pending.push(hi);
                    }
                    continue;
                }
                Type::Inter(l, r) | Type::Union(l, r, _) => {
                    pending.push(r);
                    pending.push(l);
                    continue;
                }
                Type::Refined(parent, _) | Type::Rec(parent) => {
                    pending.push(parent);
                    continue;
                }
                _ => continue,
            };
            // Through a path (`t.b.M` for a `b: t.T` whose `T <: a.T`) the member is the one
            // declared where the path's class declares it.
            let declares = |t: &Self, c: ClassId| {
                t.syms.class(c).type_aliases.get(&n) == Some(&a)
                    || t.syms.class(c).base_types.iter().any(|&(b, _)| t.syms.class(b).type_aliases.get(&n) == Some(&a))
            };
            let same_scope = prefix.map_or(true, |p| match self.types.get(p) {
                Type::This(c) | Type::Class(c, _) => declares(self, c),
                _ => self.class_of(p).map_or(false, |c| declares(self, c)),
            });
            if n == name && same_scope {
                let span = self.ast(file).def(def_id).span;
                let msg = format!(
                    "illegal cyclic type reference: upper bound {} of type {} refers back to the type itself",
                    self.show(upper),
                    self.name_str(name)
                );
                self.diags.error(file, span, msg);
                self.syms.aliases[a.idx()].bounds = Some((NOTHING, ANY));
                return;
            }
            let Some(p) = prefix else { continue };
            if links >= 32 {
                continue;
            }
            links += 1;
            if let Some(super::members::MemberInfo::Bounds(_, hi)) = self.type_member(p, n) {
                pending.push(hi);
            }
        }
    }

    /// Creates the type parameters of a class without resolving anything else, so that
    /// variances are available while other headers are still being completed; a class another
    /// thread is completing (a library class, under the loader's lock) is waited for, where its
    /// record would be read half filled.
    /// The class `c`'s type parameters with their information, as a kind query reads a formal's (`paramInfo`): a
    /// program class's made (`complete_class_tparams`), a library class's bounded from its pickle
    /// (`bound_loaded_tparams`) under the loader's lock, the class not completed, whatever its parameters' arities.
    pub(super) fn class_tparam_infos(&mut self, c: ClassId) {
        let info = self.syms.class(c);
        match info.state().get() {
            Completion::NotStarted if info.def.is_some() => {
                if !info.tparams_made && !self.make_class_tparams(c) {
                    self.complete_class(c)
                }
            }
            Completion::NotStarted => self.library_class_tparam_infos(c),
            Completion::InProgress if self.forked && !info.state().mine() => self.complete_class(c),
            _ => {}
        }
    }

    /// An application of the class `c` to `args`, the class's type parameters made first, as a written application's
    /// are: dotty's `appliedTo` reads the constructor's `typeParams`, which completes them, so a reader of the
    /// application (the comparer's variances, inference's, the variance check's) never finds them missing. A class
    /// with a definition makes them lazily (`complete_class_tparams`, which sets them before it resolves their bounds,
    /// so an F-bound's application of the class finds them); one without, a library's or a Java class's, has them
    /// from its entry, and its bounds are a kind query's (`class_tparam_infos`), not the application's. Every
    /// application the typer builds of a class by its handle, not from a written type, is made here; the count
    /// `types::unmade` tells one that is not.
    #[inline]
    pub(in crate::typer) fn applied_class(&mut self, c: ClassId, args: &[TypeId]) -> TypeId {
        if !args.is_empty() {
            self.make_tparams_for_application(c);
        }
        self.types.class(c, args)
    }

    /// The class's type parameters made for an application of it (`complete_class_tparams`), where the class has a
    /// definition and is not complete; a completed class's, and one without a definition, are there.
    #[inline]
    fn make_tparams_for_application(&mut self, c: ClassId) {
        let info = self.syms.class(c);
        if info.def.is_some() && info.state().get() != Completion::Done {
            self.make_tparams_for_application_now(c);
        }
    }

    #[cold]
    #[inline(never)]
    fn make_tparams_for_application_now(&mut self, c: ClassId) {
        self.complete_class_tparams(c);
    }

    /// The class `c` as a type constructor (`List` as a higher-kinded argument), its type parameters made as
    /// `applied_class` makes them: the store applies a constructor where a substitution meets a higher-kinded
    /// parameter (`CC[A]` with `CC := List`), as dotty's `appliedTo` does, and cannot make them there.
    pub(in crate::typer) fn ctor_of(&mut self, c: ClassId) -> TypeId {
        self.make_tparams_for_application(c);
        self.types.mk(Type::Ctor(c))
    }

    /// `Types::apply_ctor`, a class constructor's type parameters made first as `applied_class` makes them.
    pub(in crate::typer) fn applied_ctor(&mut self, ctor: TypeId, args: &[TypeId]) -> TypeId {
        if let (Type::Ctor(c), false) = (self.types.get(ctor), args.is_empty()) {
            self.make_tparams_for_application(c);
        }
        self.types.apply_ctor(ctor, args)
    }

    /// `types::unmade` (i): the class's type parameters are being made, or its completion claimed; each application of
    /// it with arguments made before now is told where the class has no parameters yet. A completion makes them
    /// without the parameter-only path's flag (`tparams_made`), and one a macro suspended is claimed again in a
    /// later build (`reopen_suspended`): what was applied meanwhile, its parameters there, is no application of an
    /// unmade class.
    pub(in crate::typer) fn unmade_made(&mut self, c: ClassId) {
        if !crate::types::unmade::on() {
            return;
        }
        let before = self.types.unmade_applied().take(c);
        if before.is_empty() || !self.syms.class(c).tparams.is_empty() {
            return;
        }
        let name = self.name_str(self.syms.class(c).name).to_string();
        for p in before {
            crate::types::unmade::tell(&format!("applied before made\t{}\t{}", name, crate::types::unmade::place(p)));
        }
    }

    /// `types::unmade` (i) at the build's end: each class of the shared region with a definition whose parameters
    /// were never made, of which an application with arguments was.
    pub(in crate::typer) fn unmade_end(&mut self) {
        if !crate::types::unmade::on() {
            return;
        }
        for (c, places) in self.types.unmade_applied().drain() {
            if crate::arena::worker_of(c.0).is_some() || c.0 as usize >= self.syms.classes.len() {
                continue;
            }
            let info = self.syms.class(c);
            if info.def.is_none() || info.tparams_made || !info.tparams.is_empty() || info.state().get() != Completion::NotStarted {
                continue;
            }
            let name = self.name_str(info.name).to_string();
            for p in places {
                crate::types::unmade::tell(&format!("applied, never made\t{}\t{}", name, crate::types::unmade::place(p)));
            }
        }
    }

    /// `types::unmade` (ii): a read of the class's type parameters where the type at hand has `nargs` arguments.
    #[inline(always)]
    #[cfg_attr(debug_assertions, track_caller)]
    pub(in crate::typer) fn unmade_read(&self, c: ClassId, nargs: usize) {
        if nargs > 0 && crate::types::unmade::on() {
            self.unmade_read_told(c, std::panic::Location::caller());
        }
    }

    #[cold]
    #[inline(never)]
    fn unmade_read_told(&self, c: ClassId, at: &'static std::panic::Location<'static>) {
        let info = self.syms.class(c);
        if info.def.is_some() && !info.tparams_made && info.tparams.is_empty() && info.state().get() == Completion::NotStarted {
            let place = if cfg!(debug_assertions) { Some((at.file(), at.line())) } else { None };
            crate::types::unmade::tell(&format!("read unmade\t{}\t{}", self.name_str(info.name), crate::types::unmade::place(place)));
        }
    }

    /// `class_tparam_infos` of a library class, out of a program class's line.
    #[cold]
    #[inline(never)]
    fn library_class_tparam_infos(&mut self, c: ClassId) {
        let info = self.syms.class(c);
        if !info.tparams_made && info.state().get() == Completion::NotStarted && !info.tparams.is_empty() {
            self.with_loader_for(crate::measure::Hold::ClassCompletion, |w| w.bound_loaded_tparams(c));
        }
    }

    pub fn complete_class_tparams(&mut self, c: ClassId) {
        let info = self.syms.class(c);
        match info.state().get() {
            // A class without a definition has its type parameters from the start; one whose
            // parameters were made already has nothing more to give here.
            Completion::NotStarted if info.def.is_some() => {
                if !info.tparams_made && !self.make_class_tparams(c) {
                    self.complete_class(c)
                }
            }
            Completion::InProgress if self.forked && !info.state().mine() => self.complete_class(c),
            _ => {}
        }
    }

    /// The type parameters of class `c` with their first-order bounds, and nothing else of the
    /// class, as dotty's `TypeParamsCompleter` gives a class's type parameters without completing
    /// it: a type application of the class needs no more (its constructor's parameters, which
    /// name other classes, wait for the class's completion), in a build that records dependencies
    /// or captures the type phase's work as in any other. A class an enum case copies its
    /// parameters from, an alias or a given completes whole; so does any class once the workers
    /// fork, where the record is published by its completion alone. Whether they were made.
    fn make_class_tparams(&mut self, c: ClassId) -> bool {
        // Once the workers fork, a class's record is published by its completion alone.
        if self.forked {
            return false;
        }
        let (file, def_id, owner, kind) = {
            let i = self.syms.class(c);
            (i.file, i.def, i.owner, i.kind)
        };
        let Some(def_id) = def_id else { return false };
        if kind == ClassKind::EnumCase {
            return false;
        }
        let def = self.ast(file).def(def_id);
        let DefKind::Class(cls) = &def.kind else { return false };
        let env = match owner {
            Owner::Local => self.anon_env(c),
            _ => self.env_at(file, owner, def.span.start),
        };
        self.dump_door("class type parameters", super::context::Entered::Class(c));
        // The parameters are the class's own tree's: made where the class is written, so that a
        // kind written as a bound is read in that file's tree and the index files each
        // parameter under it (`Namer.ClassCompleter.init` indexes a class's parameters in the
        // context the class was created in), not in the file of the application that asked.
        let free = self.free_class(c);
        self.unmade_made(c);
        let ids = self.with_env(env.clone(), |t| t.make_tparams_of(&cls.tparams, free));
        {
            let mut info = self.syms.class_mut(c);
            info.tparams = ids.iter().map(|&(_, p)| p).collect();
            info.tparams_made = true;
        }
        // A bound may name the class itself (`C[A <: C[A]]`), whose parameters are there now.
        // What the bounds name is the class's dependency, recorded as its completion records it.
        let outer = if self.deps.is_some() { Some(self.deps_enter_class(c)) } else { None };
        self.with_env(env, |t| {
            t.env.frames.push(Frame::Locals { names: Vec::new(), tparams: ids.clone(), givens: Vec::new(), classes: Vec::new(), aliases: Vec::new(), owner: t.sites.owners.len() as u32 });
            t.resolve_tparam_bounds_of(&cls.tparams, &ids, Some(c), |tp| tp.arity == 0);
        });
        if let Some(outer) = outer {
            self.deps_leave(outer);
        }
        true
    }

    /// Waits out another thread's completion of `c` (a library class's, under the loader's lock)
    /// before a worker reads the record, which it reads whole or as it stood before; off the fork
    /// nothing.
    #[inline]
    pub fn settle_class(&mut self, c: ClassId) {
        if self.forked && self.syms.class_cells.get(c.0) == Completion::InProgress && !self.syms.class_cells.mine(c.0) {
            self.complete_class(c);
        }
    }

    /// The check is what a caller inlines, the completion a call: most calls find the class
    /// complete.
    #[inline]
    pub fn complete_class(&mut self, c: ClassId) {
        if self.syms.class_cells.get(c.0) != Completion::Done {
            self.complete_class_uncompleted(c);
        } else if self.inlining.notes_demands() && self.syms.class(c).completion_noted {
            // A read of a completion is a demand of the one in progress (`Denotation.info`), as a
            // signature's read is (`demand_sig_read`).
            self.demand_class_read(c);
        }
    }

    /// The completion of the class `c`, a program class's with a definition: a completer's
    /// (`Namer.ClassCompleter`), owned at the definition as a signature's is (`sig_owner`), apart
    /// from the body the walk types under the definition's own owner (`check_item`).
    pub(super) fn class_owner(&self, c: ClassId) -> Option<crate::source::DiagOwner> {
        let info = self.syms.class(c);
        if info.def.is_none() || info.owner == Owner::Local || !self.program_file(info.file) || self.in_lifted_class(info.owner) {
            return None;
        }
        Some(crate::source::DiagOwner::sig(info.file, info.span.start))
    }

    /// A read of the class `c` whose completion recorded a demand or a report: the completion in
    /// progress demanded it (`Denotation.info`).
    fn demand_class_read(&mut self, c: ClassId) {
        if let Some(to) = self.class_owner(c) {
            self.note_demand(self.diags.owner, to);
        }
    }

    #[inline(never)]
    fn complete_class_uncompleted(&mut self, c: ClassId) {
        let state = self.syms.class(c).state().get();
        if state == Completion::Done {
            return;
        }
        // A class of the shared region after the fork is the std's or a library's (the
        // program's complete in the signature phase): claimed and completed within one hold
        // of the loader's lock, whose holder then never meets another thread's claim and so
        // never waits under the lock. A thread outside the lock that
        // finds it claimed waits for the holder.
        if self.forked && self.shared_class(c) && crate::shared::lock_depth() == 0 {
            if state == Completion::InProgress {
                self.wait_cell(crate::shared::CellKey::new(super::check::CELL_CLASS, c.0), |w| w.syms.class(c).state() == Completion::Done);
                return;
            }
            return self.with_loader_for(crate::measure::Hold::ClassCompletion, |w| w.complete_class_uncompleted(c));
        }
        // The completion cell: claimed by the first thread to find it
        // unclaimed; another thread finding it claimed waits for the completion, unless the wait
        // would close a cycle, in which case it reads the class as far as it is, as one thread would.
        // A completion a macro of the run suspended suspends each reader's unit, as a
        // `SuspendCompleter` does (`Namer.Completer.complete`), a class completer's too.
        if state == Completion::Suspended {
            self.read_suspended();
            return;
        }
        if state == Completion::InProgress || !self.syms.class_cells.claim(c.0) {
            if !self.syms.class(c).state().mine() {
                self.wait_cell(crate::shared::CellKey::new(super::check::CELL_CLASS, c.0), |w| w.syms.class(c).state().get().is_complete());
                if self.syms.class(c).state() == Completion::Suspended {
                    self.read_suspended();
                } else if self.inlining.notes_demands() && self.syms.class(c).completion_noted {
                    self.demand_class_read(c);
                }
            }
            return;
        }
        {
            if crate::types::unmade::on() && self.syms.class(c).def.is_some() {
                self.unmade_made(c);
            }
            let p = self.phase_split(super::profile::Phase::Complete, super::profile::Phase::LibraryComplete, |t| t.is_library_class(c));
            self.complete_class_now(c);
            self.phase_end(p);
            // A completion published `Suspended` (`complete_class_inner`): its reader's unit
            // suspends, as a signature's reader does (`read_suspended`).
            if self.syms.class(c).state() == Completion::Suspended {
                self.read_suspended();
            }
            if self.value_forwarders_made && self.syms.class(c).has_exports {
                self.late_value_forwarders(c);
            } else if self.forwarders_on_completion && self.syms.class(c).has_exports {
                // A program class's forwarders are members it has once complete, as dotty's
                // class completer enters them (`Namer.processExports`): a lookup that completes
                // the class finds them, a header's included.
                self.complete_class_forwarders(c);
            }
            if !self.blocked_clauses.is_empty() {
                self.blocked_clauses_of(c);
            }
            // The children of a sealed std class stand in its file: they complete with it, so
            // that the class knows them whenever it is complete. Once the outermost completion
            // is done, so that a child never meets its parent half complete.
            let info = self.syms.class(c);
            let sealed = info.kind == ClassKind::Enum || info.mods & mods::SEALED != 0;
            if sealed && info.def.is_some() && self.std.slot_of(info.file).is_some() {
                self.sealed_std_files.push(info.file);
            }
            self.outermost_completion_done();
        }
    }

    /// The sealed std files whose classes a completion left to its outermost one, which the
    /// typing's end came before (`outermost_completion_done`; a signature's completion leaves
    /// without it): completed once every body is typed, after the workers' merge or one worker's
    /// walk alike, so that a sealed std class knows its children before a match is checked
    /// against it.
    pub(super) fn complete_pending_sealed_files(&mut self) {
        self.sealed_std_files.sort_unstable();
        self.sealed_std_files.dedup();
        self.outermost_completion_done();
    }

    /// Once no completion is under way, the files of the sealed std classes completed meanwhile
    /// complete their classes, so that the sealed ones know their children.
    pub(super) fn outermost_completion_done(&mut self) {
        if self.completing == 0 {
            loop {
                // A file of several sealed classes is completed once (`Option`, `Either` and `List`).
                self.sealed_std_files.sort_unstable();
                self.sealed_std_files.dedup();
                while let Some(file) = self.sealed_std_files.pop() {
                    self.complete_file_classes(file);
                }
                if self.pending_mirror_parents.is_empty() {
                    break;
                }
                self.complete_pending_mirror_parents();
            }
            self.late_naming_done();
        }
    }

    /// Outside every completion, the overload sets and the unsettled std entries made since the
    /// final passes named (`name_late_alternatives`).
    pub(super) fn late_naming_done(&mut self) {
        if self.completing == 0 {
            if let Some(from) = self.late_naming_from.take() {
                self.name_late_alternatives(from);
            }
        }
    }

    fn complete_class_now(&mut self, c: ClassId) {
        if self.shared_class(c) {
            return self.with_loader_for(crate::measure::Hold::ClassCompletion, |w| w.complete_class_now_unlocked(c));
        }
        self.complete_class_now_unlocked(c)
    }

    fn complete_class_now_unlocked(&mut self, c: ClassId) {
        if super::prep::capturing() {
            self.prep_note_class('C', c);
        }
        self.completing += 1;
        let outer = if self.deps.is_some() { Some(self.deps_enter_class(c)) } else { None };
        if self.made_in_block(self.syms.class(c).owner) {
            self.complete_class_inner(c);
        } else {
            self.once(|t| t.complete_class_inner(c));
        }
        if let Some(outer) = outer {
            self.deps_leave(outer);
        }
        self.leave_completion();
    }

    /// The end of a completion; the outermost one settles the output names of the library
    /// classes completed under it.
    pub(super) fn leave_completion(&mut self) {
        self.completing -= 1;
        // A sealed class's companion whose `Mirror.Sum` waits (`set_deferred_mirror_parent`) is in
        // progress, its cell claimed: decided once this thread's completions are done, whichever
        // completion that is, so that no other worker waits on it past them.
        if self.completing == 0 && !self.pending_mirror_parents.is_empty() {
            self.complete_pending_mirror_parents();
        }
        self.settle_pending_names();
    }

    /// Names the members of the library classes whose completion ended under another
    /// completion or under a naming, once neither is under way.
    pub(super) fn settle_pending_names(&mut self) {
        if self.completing > 0 || self.naming_library > 0 {
            return;
        }
        while let Some(c) = self.pending_library_names.pop() {
            self.name_library_members(c);
        }
    }

    fn complete_class_inner(&mut self, c: ClassId) {
        let (file, def_id, owner, kind) = {
            let i = self.syms.class(c);
            (i.file, i.def, i.owner, i.kind)
        };
        self.syms.class_mut(c).state().set(Completion::InProgress);
        let self_args_done = |t: &mut Self| {
            let targs: Vec<TypeId> =
                t.syms.class(c).tparams.clone().iter().map(|&p| t.types.param(p)).collect();
            t.types.class(c, &targs)
        };
        let Some(def_id) = def_id else {
            // A class read from a jar, or a synthesized enum companion, which is the enum's
            // `Mirror.Sum` (`SyntheticMembers.addMirrorSupport`).
            let enum_companion = kind == ClassKind::Object
                && self.syms.class(c).companion.is_some_and(|e| self.syms.class(e).kind == ClassKind::Enum && self.syms.class(e).def.is_some());
            // The companion the namer made for an enum's class case of the sources
            // (`enter_enum_case_companion`), the case's `Mirror.Product`.
            let case_companion = self.syms.class(c).made_companion
                && self.syms.class(c).companion.is_some_and(|k| self.syms.class(k).kind == ClassKind::EnumCase && self.syms.class(k).def.is_some());
            if self.loaded.is_some() && !enum_companion && !case_companion {
                self.complete_loaded_class(c);
                return;
            }
            if let Some(mirror) = self.mirror_parent(c).filter(|_| enum_companion || case_companion) {
                let t = self.types.class(mirror, &[]);
                let span = self.syms.class(c).span;
                self.set_parents(c, vec![(t, span)]);
                self.syms.class_mut(c).desugared_parents = 1;
                self.syms.class_mut(c).state().set(Completion::Done);
                return;
            }
            let self_ty = self_args_done(self);
            let mut info = self.syms.class_mut(c);
            info.base_types.push((c, self_ty));
            info.state().set(Completion::Done);
            return;
        };
        let def = self.ast(file).def(def_id);
        let env = match owner {
            Owner::Local => self.anon_env(c),
            _ => self.env_at(file, owner, def.span.start),
        };
        // What the completion reports and demands is the class's own (`class_owner`): its
        // parents, its constructor, its bounds; a suspension met in it suspends the completion,
        // published `Suspended` for its readers (`completion_done`), as a `SuspendCompleter`
        // replaces any completer that met one (`Namer.Completer.complete`).
        self.dump_door("class completion", super::context::Entered::Class(c));
        let outer_owner = self.class_owner(c).map(|o| self.enter_owner(o));
        let marks = (self.inlining.demands.len(), self.diags.items.len());
        self.inlining.sig_marks.push(Some(self.inlining.typing_suspensions));
        self.with_env(env, |t| match &def.kind {
            DefKind::Class(cls) => {
                t.complete_class_def(c, kind, cls, owner);
                t.seal_primary_ctor(c);
            }
            DefKind::Given(g) => {
                let ids = t.make_tparams(&g.tparams);
                t.syms.class_mut(c).tparams = ids.iter().map(|&(_, p)| p).collect();
                t.env.frames.push(Frame::Locals { names: Vec::new(), tparams: ids.clone(), givens: Vec::new(), classes: Vec::new(), aliases: Vec::new(), owner: t.sites.owners.len() as u32 });
                t.resolve_tparam_bounds(&g.tparams, &ids);
                let existing = t.syms.class(c).ctor_syms.clone();
                let ctor = t.resolve_clauses(&g.clauses, Some(existing), &g.tparams, &ids, Some(c), Some(c));
                t.syms.class_mut(c).ctor = ctor;
                // A structural instance over constructor calls has those parents (`given t: P()
                // with Q`), else its type is its one parent.
                let parents: Vec<(TypeId, Span)> = if g.parents.is_empty() {
                    vec![(t.resolve_type(g.ty), t.cur_ast().ty_spans[g.ty.idx()])]
                } else {
                    g.parents.iter().map(|p| (t.resolve_type(p.ty), t.cur_ast().ty_spans[p.ty.idx()])).collect()
                };
                t.set_parents(c, parents);
            }
            DefKind::TypeAlias { tparams, rhs, upper, .. } => {
                let ids = t.make_tparams(tparams);
                t.syms.class_mut(c).tparams = ids.iter().map(|&(_, p)| p).collect();
                t.env.frames.push(Frame::Locals { names: Vec::new(), tparams: ids.clone(), givens: Vec::new(), classes: Vec::new(), aliases: Vec::new(), owner: t.sites.owners.len() as u32 });
                t.resolve_tparam_bounds(tparams, &ids);
                // Read off the right side as written, as an alias's (`AliasInfo::js`).
                let js = rhs.is_some_and(|r| t.written_js_alias(r));
                let under = rhs.map_or(ERROR, |r| t.resolve_type(r));
                t.syms.class_mut(c).underlying = Some(under);
                t.syms.class_mut(c).underlying_js = js;
                t.set_parents(c, Vec::new());
                if let Some(b) = *upper {
                    let bt = t.resolve_type(b);
                    t.set_opaque_bound(c, under, bt, t.cur_ast().ty_spans[b.idx()]);
                }
            }
            _ => {}
        });
        let done = self.completion_done();
        self.inlining.sig_marks.pop();
        if let Some(outer) = outer_owner {
            if self.inlining.demands.len() > marks.0 || self.diags.items.len() > marks.1 {
                self.syms.class_mut(c).info.completion_noted = true;
            }
            self.leave_owner(outer, false);
        }
        // `NoInits` of the class's own template (`setNoInitsFlags`), recorded with the class for the
        // emitters, which read no source (`elaborate::no_inits`).
        if self.program_file(file) || !self.in_jar(file) {
            let own = self.class_no_inits(c);
            self.syms.class_mut(c).info.no_inits_recorded = if own { 1 } else { 2 };
        }
        // A companion whose mirror parent waits stays in progress (`set_deferred_mirror_parent`).
        if !self.pending_mirror_parents.iter().any(|&(p, _)| p == c) {
            self.syms.class_mut(c).state().set(done);
        }
    }

    fn complete_class_def(&mut self, c: ClassId, kind: ClassKind, cls: &'a ast::ClassDef, owner: Owner) {
        let enum_class = match (kind, owner) {
            (ClassKind::EnumCase, Owner::Class(companion)) => self.syms.class(companion).companion,
            _ => None,
        };
        let mut tparam_asts: &[ast::TypeParam] = &cls.tparams;
        let mut inherited = false;
        if let Some(e) = enum_class {
            self.complete_class(e);
            if let Some(copied) = self.copied_enum_tparams(cls, e) {
                tparam_asts = copied;
                inherited = true;
            }
            // `typeParamIsReferenced`'s error: a case with type parameters of its own, or a value case, may not name
            // the enum's, which are not in its scope.
            if !cls.tparams.is_empty() || cls.clauses.is_empty() {
                self.check_enum_tparam_reference(cls, e);
            }
        }
        // The parameters a type application of the class made already, with their first-order
        // bounds (`make_class_tparams`), are the class's.
        let made = self.syms.class(c).tparams_made && !inherited;
        let ids: Vec<(Name, TParamId)> = if made {
            self.syms.class(c).tparams.iter().map(|&p| (self.syms.tparam(p).name, p)).collect()
        } else {
            let free = self.free_class(c);
            self.make_tparams_of(tparam_asts, free)
        };
        self.syms.class_mut(c).tparams = ids.iter().map(|&(_, p)| p).collect();
        self.env.frames.push(Frame::Locals { names: Vec::new(), tparams: ids.clone(), givens: Vec::new(), classes: Vec::new(), aliases: Vec::new(), owner: self.sites.owners.len() as u32 });
        // The bound of a higher-kinded parameter names a class that may extend this one
        // (`FromIterator[+C[X] <: Iterable[X]]`, `Iterable extends FromIterator[Iterable]`),
        // so it is resolved once the class is complete enough to be extended.
        if !made {
            self.resolve_tparam_bounds_of(tparam_asts, &ids, Some(c), |tp| tp.arity == 0);
        }
        let existing = self.syms.class(c).ctor_syms.clone();
        // Scala copies the type parameters of the enum to a case without their context bounds.
        let bounds_for_ctor: &[ast::TypeParam] = if inherited { &[] } else { tparam_asts };
        // A private constructor's parameters are left out: `private[this]` makes it local (`PrivateLocal`, no position
        // is held), which the parser does not keep apart from `private`.
        let ctor_of = (self.syms.class(c).mods & mods::PRIVATE_CTOR == 0).then_some(c);
        let ctor = self.resolve_clauses(&cls.clauses, Some(existing), bounds_for_ctor, &ids, Some(c), ctor_of);
        // A case class's first written clause is a plain one (Desugar.scala 758-760, `CaseClassMissingNonImplicitParamList`,
        // E144; an enum's class case among them, `isCaseClass` at 721), told at its name; a context bound's evidence
        // clause is not written (its span empty).
        if (self.syms.class(c).mods & mods::CASE != 0 && kind == ClassKind::Class) || kind == ClassKind::EnumCase {
            if cls.clauses.iter().find(|cl| cl.span.end > cl.span.start).is_some_and(|cl| cl.is_using) {
                let at = self.syms.class(c).def.map_or(self.syms.class(c).span, |d| self.cur_ast().def(d).span);
                self.error_by(crate::source::Group::Typer, at, "A case class must have at least one leading non-implicit parameter list");
            }
        }
        if kind == ClassKind::Trait {
            if let Some(p) = cls.clauses.iter().flat_map(|cl| cl.params.iter()).find(|p| {
                matches!(self.cur_ast().ty(p.ty), TyExpr::ByName(_))
            }) {
                self.error(p.span, "implementation restriction: traits cannot have by name parameters");
            }
        }
        if kind == ClassKind::Enum {
            // The values of an enum of a block or of a class are its companion's, made with each
            // instance of it: its cases call its constructor, which takes what it captures or
            // its enclosing instance.
            let instance = match self.syms.class(c).owner {
                Owner::Local => true,
                Owner::Class(o) => self.syms.class(o).kind != ClassKind::Object,
                Owner::Package(_) => false,
            };
            self.syms.class_mut(c).stateful = instance || !ctor.is_empty() || self.body_has_initializers(&cls.body);
        }
        // A case class's selectors (`mods::SELECTOR`) take their fields' types with the class, as
        // the fields do, so that no selector's signature is completed and published on its own:
        // the field's own signature where it is a value's, as it is. Where the class check makes
        // no selector bodies (`emits_bodies`), each is completed where it is first asked for, as
        // dotty's completer does (`complete_sig_inner`).
        if let Some(first) = ctor.first().filter(|_| self.emits_bodies && self.has_selectors(c)) {
            for (i, p) in first.params.iter().enumerate() {
                let Some(s) = self.selector_of_field(c, i) else { continue };
                if self.syms.sym(s).sig.is_none() {
                    let Some(field) = self.syms.sym(p.sym).sig.clone() else { continue };
                    let sig = if field.tparams.is_empty() && field.clauses.is_empty() { field } else { Arc::new(MethodSig::value(field.ret)) };
                    let mut info = self.syms.sym_mut(s);
                    info.sig = Some(sig);
                    info.state().set(Completion::Done);
                }
            }
        }
        self.syms.class_mut(c).ctor = ctor;

        let mut parents: Vec<(TypeId, Span)> = Vec::new();
        let mut trait_calls: Vec<(ClassId, crate::tir::ParentCall)> = Vec::new();
        // The clause of a first parent typed ahead and refused (`first_parent_refused_ahead`).
        let mut refused_ahead: Option<Span> = None;
        for (i, p) in cls.parents.iter().enumerate() {
            let t = match self.bare_generic_class(p).filter(|_| i == 0 && enum_class.is_none()) {
                // `extends Box(7)` leaves the type arguments of the superclass to inference.
                Some(parent) => match self.type_parent_ctor(c, Some(p), parent, None, false) {
                    Some((call, ty)) => {
                        self.inferred_parent_args.insert(c, call);
                        ty
                    }
                    None => ERROR,
                },
                // So does `extends Plain(3)` those of a parameterized trait, as scalac's
                // `typedParent` types the application; its arguments are passed as typed here.
                None => match self.bare_generic_trait(p).filter(|_| kind != ClassKind::Trait) {
                    Some(tr) => match self.type_parent_ctor(c, Some(p), tr, None, false) {
                        Some((call, ty)) => {
                            trait_calls.push((tr, call));
                            ty
                        }
                        None => ERROR,
                    },
                    None => self.resolve_type(p.ty),
                },
            };
            let span = self.cur_ast().ty_spans[p.ty.idx()];
            if i == 0 && enum_class.is_none() && self.first_parent_refused_ahead(c, p, t) {
                refused_ahead = Some(span);
            }
            parents.push((t, span));
        }
        // A parent's type names no constructor parameter (`extends outer.Foo(outer)`), as dotty's
        // `checkParentType` refuses it: the parent is constructed before the parameters are the
        // class's fields.
        let params: Vec<SymId> = self.syms.class(c).ctor.iter().flat_map(|cl| cl.params.iter().map(|p| p.sym)).collect();
        if !params.is_empty() {
            for &(t, span) in &parents {
                if let Some(&p) = params.iter().find(|&&p| self.types.names_term(t, &[p])) {
                    let msg = format!(
                        "The type of a class parent cannot refer to constructor parameters, but {} refers to {}",
                        self.show(t),
                        self.name_str(self.syms.sym(p).name)
                    );
                    self.error_by(crate::source::Group::PostTyper, span, msg);
                }
            }
        }
        if !trait_calls.is_empty() {
            self.inferred_trait_args.insert(c, std::sync::Arc::from(trait_calls));
        }
        if let Some(e) = enum_class {
            // `case A extends E(1)` leaves the type arguments of a generic enum to inference.
            let bare = self.enum_parent_clause(self.env.file, cls, e).filter(|p| {
                !p.args.is_empty()
                    && !matches!(self.cur_ast().ty(p.ty), TyExpr::Apply(..))
                    && !self.syms.class(e).tparams.is_empty()
            });
            if let Some(clause) = bare {
                if let Some((args, ty)) = self.type_enum_parent(c, cls, e, None) {
                    let span = self.cur_ast().ty_spans[clause.ty.idx()];
                    if let Some(slot) = parents.iter_mut().find(|(_, s)| *s == span) {
                        slot.0 = ty;
                    }
                    self.inferred_parent_args.insert(c, args);
                }
            }
            let has_enum_parent = parents.iter().any(|&(t, _)| self.class_of(t) == Some(e));
            let etparams = self.syms.class(e).tparams.clone();
            let enum_word = format!("class {}", self.name_str(self.syms.class(e).name));
            if cls.parents.is_empty() && !has_enum_parent {
                let args: Option<Vec<TypeId>> = if etparams.is_empty() {
                    // `enumClassTypeRef` (Desugar.scala 871-881): a nongeneric enum's own type.
                    Some(Vec::new())
                } else if inherited {
                    // The enum applied to the case's type parameters it took from the enum.
                    Some(ids.iter().map(|&(_, p)| self.types.param(p)).collect())
                } else if !cls.tparams.is_empty() {
                    // A class case with type parameters of its own: `enumClassTypeRef`'s error, the enum applied to an
                    // `AnyRef` per type parameter of the case (`constrTparams.map(_ => anyRef)`, `defn.AnyRefAlias`).
                    // Typing it (`typedAppliedTypeTree`) keeps as many as the enum takes, and too few leave no class
                    // type, whose `WrongNumberOfTypeArgs` at the error's position the reporter hides
                    // (`UniqueMessagePositions`): `checkEnumParent` repairs it.
                    let at = self.typed_enum_case_start(c);
                    self.error(at, "explicit extends clause needed because both enum case and enum class have type parameters");
                    let any_ref = self.b.t_any_ref;
                    (cls.tparams.len() >= etparams.len()).then(|| etparams.iter().map(|_| any_ref).collect())
                } else {
                    Some(self.interpolated_enum_args(c, &enum_word, &etparams))
                };
                if let Some(args) = args {
                    let t = self.applied_class(e, &args);
                    parents.insert(0, (t, self.syms.class(c).span));
                }
            }
            // `Checking.checkEnumParent` (Checking.scala 1606-1626): a first parent that does not derive from the enum is
            // reported at the case, and the enum applied to its parameters' lower bounds is prepended to the parents.
            let first = parents.first().and_then(|&(t, _)| self.class_of(t));
            if !first.is_some_and(|k| k == e || self.derives_from(k, e)) {
                let span = self.syms.class(c).span;
                self.error(span, format!("enum case does not extend its enum {}", enum_word));
                let args: Vec<TypeId> = etparams.iter().map(|&p| self.syms.tparam(p).lower).collect();
                let t = self.applied_class(e, &args);
                parents.insert(0, (t, span));
            }
        }
        // A trait whose first parent is `Any` as resolved, written so or through an alias, is
        // universal (`mods::UNIVERSAL`): dotty's `Namer.ensureFirstIsClass` keeps a real class
        // first, where a trait first gets `Object` before it.
        if kind == ClassKind::Trait && parents.first().is_some_and(|&(t, _)| self.dealias_canonical(t) == ANY) {
            self.syms.class_mut(c).mods |= mods::UNIVERSAL;
        }
        if self.desugared_parents(c, kind, &mut parents) {
            self.set_deferred_mirror_parent(c, parents, refused_ahead);
        } else {
            self.set_parents_of(c, parents, refused_ahead);
        }
        // The self type may name a class that extends this one (tapir's
        // `EndpointTransputMacros[T] { this: EndpointTransput[T] => }`), so it is resolved once
        // this class is complete enough to be extended.
        if let Some(t) = cls.self_type {
            self.syms.class_mut(c).state().set(Completion::Done);
            let declared = self.resolve_type(t);
            let self_ty = self.syms.class(c).base_types[0].1;
            {
                let mut info = self.syms.class_mut(c);
                info.declared_self = Some(declared);
                info.this_type = Some(self.types.inter(self_ty, declared));
            }
            if self.syms.class(c).base_types.len() > 1 && refused_ahead.is_none() {
                self.check_self_types(c);
            }
        }
        if self.syms.class(c).value_class {
            self.check_value_class(c, cls);
        }
        if kind == ClassKind::Enum
            && (self.has_evidence_traits(c) || self.inherits_trait_statements(c) || self.syms.class(c).superclass.is_some())
        {
            self.syms.class_mut(c).stateful = true;
        }
        if let Some(sym) = self.syms.class(c).singleton {
            let ty = self.syms.class(c).parents.first().copied().unwrap_or(ERROR);
            let mut s = self.syms.sym_mut(sym);
            s.sig = Some(Arc::new(MethodSig::value(ty)));
            s.state().set(Completion::Done);
        }
        if tparam_asts.iter().any(|tp| tp.arity > 0) {
            self.syms.class_mut(c).state().set(Completion::Done);
            self.resolve_tparam_bounds_of(tparam_asts, &ids, Some(c), |tp| tp.arity > 0);
        }
    }

    /// The signature of the primary constructor as an alternative next to the secondaries:
    /// the class's own type parameters, which an application instantiates afresh.
    pub(super) fn seal_primary_ctor(&mut self, c: ClassId) {
        let Some(sym) = self.syms.class(c).primary_ctor else { return };
        let info = self.syms.class(c);
        let sig = MethodSig { tparams: info.tparams.clone(), clauses: info.ctor.clone(), ret: info.base_types[0].1, declared: crate::tir::NO_TYPE };
        let mut s = self.syms.sym_mut(sym);
        s.sig = Some(Arc::new(sig));
        s.state().set(Completion::Done);
    }

    /// Whether `owner` is static as dotty's `isStatic` reads a class's owner: a package, or a module
    /// that is itself so placed: an object, an object nested in a class (`inner_object`, a module
    /// where that class is one), or a given with no parameters, which dotty makes a module (`given
    /// G: T with {..}`; one with parameters is a class and its instances).
    fn is_module_owner(&self, owner: Owner) -> bool {
        match owner {
            Owner::Package(_) => true,
            Owner::Class(o) => {
                let info = self.syms.class(o);
                let module = match info.kind {
                    ClassKind::Object => info.local_module.is_none(),
                    ClassKind::Class => info.inner_object.is_some(),
                    ClassKind::GivenImpl => info.tparams.is_empty() && info.ctor.iter().all(|cl| cl.params.is_empty()),
                    _ => false,
                };
                module && self.is_module_owner(info.owner)
            }
            Owner::Local => false,
        }
    }

    /// scalac's restrictions on a value class, in its words: placed statically, one parameter,
    /// which is no var, and a body without fields, nested classes or objects.
    #[cold]
    fn check_value_class(&mut self, c: ClassId, cls: &'a ast::ClassDef) {
        let span = self.syms.class(c).span;
        if self.syms.class(c).mods & mods::ABSTRACT != 0 {
            self.error(span, "Value classes may not be abstract");
        }
        // dotty's `!clazz.isStatic` (`Checking.scala` 871-872, `ValueClassesMayNotBeContainted` at 3.8.4).
        let owner = self.syms.class(c).owner;
        if !self.is_module_owner(owner) {
            let place = if matches!(owner, Owner::Local) { "local class" } else { "member of another class" };
            self.error(span, format!("Value classes may not be a {place}"));
        }
        let params: Vec<&ast::Param> = cls.clauses.iter().filter(|cl| !cl.is_using).flat_map(|cl| cl.params.iter()).collect();
        match params.as_slice() {
            [] => self.error(span, "Value class needs one val parameter"),
            [p, ..] => {
                if p.mods & mods::MUTABLE != 0 {
                    self.error(p.span, "A value class parameter may not be a var");
                }
                if let Some(extra) = params.get(1) {
                    self.error(extra.span, "value class can only have one non `erased` parameter");
                }
                let field = self.syms.class(c).ctor.first().and_then(|cl| cl.params.first()).map(|f| f.ty);
                match field.and_then(|t| self.class_of(t)) {
                    Some(k) if k == c => self.error(p.span, "value class cannot wrap itself"),
                    Some(k) if self.syms.class(k).value_class => {
                        self.error(p.span, "value class may not wrap another user-defined value class")
                    }
                    _ => {}
                }
            }
        }
        let ast = self.cur_ast();
        for stmt in &cls.body {
            let ast::Stmt::Def(d) = stmt else { continue };
            let def = ast.def(*d);
            let problem = match &def.kind {
                DefKind::Fun(_) if def.name == names::INIT => Some("Value classes may not define a secondary constructor"),
                DefKind::Val { .. } => Some("Value classes may not define non-parameter field"),
                DefKind::Class(inner) if inner.kind == ast::ClassKind::Object => {
                    Some("Value classes may not define non-parameter field")
                }
                DefKind::Class(_) => Some("Value classes may not define an inner class"),
                _ => None,
            };
            if let Some(msg) = problem {
                self.error(def.span, msg);
            }
        }
    }

    /// The generic class that a parent clause names without type arguments while passing
    /// constructor arguments.
    /// A type prefix that starts at a def taking only using clauses, as `quotes.reflect.Position`
    /// does under scalac through `transparent inline def quotes`: the objects selected from its
    /// result are the same whatever the def returns, so the prefix is the last of them.
    fn def_prefix(&mut self, q: TyExprId, s: SymId) -> Option<TypeId> {
        let is_def = self.syms.sym(s).kind == SymKind::Def;
        let sig = self.sig_of(s);
        if !is_def || !sig.clauses.iter().all(|c| c.is_using) {
            return None;
        }
        let ret = sig.ret;
        let ast = self.cur_ast();
        let mut names = Vec::new();
        let mut cur = q;
        while let TyExpr::Select(inner, n) = ast.ty(cur) {
            names.push(n);
            cur = inner;
        }
        if !matches!(ast.ty(cur), TyExpr::Name(head) if head == self.syms.sym(s).name) {
            return None;
        }
        let mut ty = ret;
        for n in names.into_iter().rev() {
            let (member, _) = self.find_member(ty, n)?;
            let member_ty = self.sig_of(member).ret;
            let member_ty = self.deref(member_ty);
            match self.types.get(member_ty) {
                Type::Class(c, _) if self.syms.class(c).kind == ClassKind::Object => ty = member_ty,
                Type::Term(m) => match self.syms.sym(m).kind {
                    SymKind::Object(c) => ty = self.types.class(c, &[]),
                    _ => return None,
                },
                _ => return None,
            }
        }
        matches!(self.types.get(ty), Type::Class(c, _) if self.syms.class(c).kind == ClassKind::Object).then_some(ty)
    }

    /// A generic trait with ordinary parameters named without type arguments in a parent clause
    /// that passes it arguments.
    fn bare_generic_trait(&mut self, p: &ast::Parent) -> Option<ClassId> {
        if p.args.is_empty() || matches!(self.cur_ast().ty(p.ty), TyExpr::Apply(..)) {
            return None;
        }
        let ctor = self.resolve_type_ctor(p.ty);
        let Type::Ctor(parent) = self.types.get(ctor) else { return None };
        self.complete_class(parent);
        let info = self.syms.class(parent);
        let generic = info.kind == ClassKind::Trait && !info.tparams.is_empty() && info.js == JsKind::Scala;
        (generic && !info.ctor.is_empty() && !self.is_evidence_trait(parent)).then_some(parent)
    }

    fn bare_generic_class(&mut self, p: &ast::Parent) -> Option<ClassId> {
        if p.args.is_empty() || matches!(self.cur_ast().ty(p.ty), TyExpr::Apply(..)) {
            return None;
        }
        let ctor = self.resolve_type_ctor(p.ty);
        let Type::Ctor(parent) = self.types.get(ctor) else { return None };
        self.complete_class(parent);
        let info = self.syms.class(parent);
        (info.kind == ClassKind::Class && info.js != JsKind::Native).then_some(parent)
    }

    /// A class case without type parameters copies those of its enum, unless it has an extends
    /// clause and mentions none of them.
    pub(super) fn copied_enum_tparams(&self, case: &ast::ClassDef, e: ClassId) -> Option<&'a [ast::TypeParam]> {
        if !case.tparams.is_empty() || case.clauses.is_empty() {
            return None;
        }
        let info = self.syms.class(e);
        let ast = self.ast(info.file);
        let DefKind::Class(ecls) = &ast.def(info.def?).kind else { return None };
        if ecls.tparams.is_empty() {
            return None;
        }
        let names: Vec<Name> = ecls.tparams.iter().map(|tp| tp.name).collect();
        let copies = case.parents.is_empty() || enum_tparam_reference(ast, case, &names).is_some();
        copies.then_some(&ecls.tparams[..])
    }

    /// `typeParamIsReferenced`'s error (DesugarEnums.scala 218-220) for a case with type parameters of its own or a
    /// value case: the first reference to one of the enum's type parameters.
    fn check_enum_tparam_reference(&mut self, case: &ast::ClassDef, e: ClassId) {
        let info = self.syms.class(e);
        let Some(def) = info.def else { return };
        let DefKind::Class(ecls) = &self.ast(info.file).def(def).kind else { return };
        let names: Vec<Name> = ecls.tparams.iter().map(|tp| tp.name).collect();
        if names.is_empty() {
            return;
        }
        if let Some((name, span)) = enum_tparam_reference(self.cur_ast(), case, &names) {
            let msg = format!("illegal reference to type parameter {} from enum case", self.name_str(name));
            self.error(span, msg);
        }
    }

    /// Where the tree of the typed enum case `c` starts, its annotations' or its `case` keyword's (`cdef.srcPos.startPos`).
    fn typed_enum_case_start(&self, c: ClassId) -> Span {
        let span = self.syms.class(c).span;
        let notes = &self.ast(self.syms.class(c).file).notes.typed_enum_cases;
        let start = notes.binary_search_by_key(&span.start, |&(name, _)| name).ok().map_or(span.start, |i| notes[i].1);
        Span::new(start, start)
    }

    /// `DesugarEnums.interpolatedEnumParent` (DesugarEnums.scala 66-83): the type arguments of a generic enum a value
    /// case writes no parent for, each parameter's lower bound where it is covariant and its upper where it is
    /// contravariant, a bound that names none of the enum's parameters (`isGround`); an error else.
    fn interpolated_enum_args(&mut self, c: ClassId, enum_word: &str, etparams: &[TParamId]) -> Vec<TypeId> {
        let mut args = Vec::with_capacity(etparams.len());
        for &p in etparams {
            let info = self.syms.tparam(p);
            let (variance, lower, upper, name) = (info.variance, info.lower, info.upper, info.name);
            let ground = |t: &Self, b: TypeId| !t.mentions_tparam_of(b, Some(etparams));
            let arg = match variance {
                1 if ground(self, lower) => Some(lower),
                -1 if ground(self, upper) => Some(upper),
                _ => None,
            };
            args.push(arg.unwrap_or_else(|| {
                let problem = if variance == 0 { "is invariant" } else { "has bounds that depend on a type parameter in the same parameter list" };
                let msg = format!(
                    "cannot determine type argument for enum parent {},\ntype parameter type {} {}",
                    enum_word,
                    self.name_str(name),
                    problem
                );
                let span = self.syms.class(c).span;
                self.error(span, msg);
                ERROR
            }));
        }
        args
    }

    /// Whether an ancestor trait has parameters, using clauses or context bounds for `c` to fill in.
    pub(super) fn has_evidence_traits(&self, c: ClassId) -> bool {
        let info = self.syms.class(c);
        info.base_types[1 + info.rule_prefix as usize..].iter().any(|&(b, _)| self.has_trait_params(b))
    }

    pub(super) fn is_evidence_trait(&self, c: ClassId) -> bool {
        let info = self.syms.class(c);
        info.kind == ClassKind::Trait && !info.ctor.is_empty() && info.ctor.iter().all(|cl| cl.is_using)
    }

    fn body_has_initializers(&self, body: &[ast::Stmt]) -> bool {
        let ast = self.cur_ast();
        body.iter().any(|stmt| match *stmt {
            ast::Stmt::Expr(_) => true,
            ast::Stmt::Def(d) => {
                let def = ast.def(d);
                match &def.kind {
                    DefKind::Val { rhs, .. } => rhs.is_some() && def.mods & mods::LAZY == 0,
                    DefKind::Given(g) => !(g.tparams.is_empty() && g.clauses.is_empty()),
                    _ => false,
                }
            }
            ast::Stmt::Import(_) => false,
        })
    }

    /// The parents dotty's `Desugar.classDef` adds after the written ones: `Product` and
    /// `Serializable` to a case class or case object that is no enum case, `scala.reflect.Enum`
    /// to an enum; and the one `SyntheticMembers.addMirrorSupport` adds, `Mirror.Singleton` to a
    /// case object and an enum's singleton case (`mirror_parent`). One the class writes itself is
    /// not written twice.
    /// Whether the mirror parent waits for the class's written parents (`set_deferred_mirror_parent`).
    fn desugared_parents(&mut self, c: ClassId, kind: ClassKind, parents: &mut Vec<(TypeId, Span)>) -> bool {
        let (is_case, span, before) = {
            let info = self.syms.class(c);
            (info.mods & mods::CASE != 0, info.span, info.desugared_parents)
        };
        let mut deferred = false;
        // An object nested in a class or a block is a class of teq's with its module's val.
        let module = self.mirror_module(c);
        let added: [Option<ClassId>; 3] = match kind {
            ClassKind::Class | ClassKind::Object if is_case => [self.b.product, self.java_serializable_class(), self.mirror_parent(c)],
            ClassKind::Enum => [self.b.reflect_enum, None, None],
            _ if module && self.defers_mirror_parent(c) => {
                deferred = true;
                [None, None, None]
            }
            ClassKind::EnumCase | ClassKind::Object => [self.mirror_parent(c), None, None],
            _ if module => [self.mirror_parent(c), None, None],
            _ => {
                if before != 0 {
                    self.syms.class_mut(c).desugared_parents = 0;
                }
                return false;
            }
        };
        parents.reserve(2);
        let mut count = 0;
        for p in added.into_iter().flatten() {
            // A mirror parent `SyntheticMembers.addMirrorSupport` adds beside a written one of its
            // class is a parent of its own, as the typed tree has both (the backends keep one
            // interface); `Desugar.classDef`'s are not added twice.
            let written = !self.is_mirror_class(p)
                && parents.iter().any(|&(t, _)| match self.types.get(t) {
                    Type::Class(k, _) => k == p,
                    _ => self.class_of(t) == Some(p),
                });
            if !written {
                // `Product` and `Enum` have their class types among the builtins.
                // `java.io.Serializable`'s, once complete, is the first of its base types.
                let t = match p {
                    _ if Some(p) == self.b.product => self.b.t_product,
                    _ if Some(p) == self.b.reflect_enum => self.b.t_enum,
                    _ => match self.syms.class(p).base_types.first() {
                        Some(&(k, t)) if k == p && self.syms.class(p).tparams.is_empty() => t,
                        _ => self.types.class(p, &[]),
                    },
                };
                debug_assert_eq!(t, self.types.class(p, &[]), "the class type of {}", self.class_path(p));
                parents.push((t, span));
                count += 1;
            }
        }
        if before != count {
            self.syms.class_mut(c).desugared_parents = count;
        }
        deferred
    }

    /// The written parents of a sealed class's companion, its `Mirror.Sum` left to the outermost
    /// completion (`complete_pending_mirror_parents`), as `SyntheticMembers.addMirrorSupport` adds
    /// it after typing: the classes of the sealed class's file decide it, and they may look into
    /// the companion (`extends FakeEnumType.Value`) or be under way themselves (`sealed trait S
    /// extends S.Named`), which the written parents serve, the companion in progress until then.
    fn set_deferred_mirror_parent(&mut self, c: ClassId, parents: Vec<(TypeId, Span)>, refused_ahead: Option<Span>) {
        let errors = self.diags.error_count();
        self.set_parents_of(c, parents.clone(), refused_ahead);
        // Parents in error take no mirror, whose second linearisation would report them again: a first parent
        // refused ahead is in error too.
        if self.diags.error_count() == errors && refused_ahead.is_none() {
            self.pending_mirror_parents.push((c, parents));
        }
    }

    /// The companions whose mirror parent waited for the outermost completion: the classes of
    /// their sealed classes' files complete now, none of them half complete, and each companion
    /// takes its `Mirror.Sum` where the class is a generic sum, then is complete.
    fn complete_pending_mirror_parents(&mut self) {
        while let Some((c, parents)) = self.pending_mirror_parents.pop() {
            // A shared class's (the std's) under the loader's lock, as its completion was.
            if self.shared_class(c) {
                self.with_loader_for(crate::measure::Hold::ClassCompletion, |w| w.complete_pending_mirror_parent(c, parents));
            } else {
                self.complete_pending_mirror_parent(c, parents);
            }
        }
        self.settle_pending_names();
    }

    /// The pending mirror parents of the shared classes, under the loader's lock at the end of its
    /// outermost hold; the program's stay for their thread's completions' end (`leave_completion`).
    pub(super) fn complete_pending_shared_mirror_parents(&mut self) {
        let mut kept = Vec::new();
        while let Some((c, parents)) = self.pending_mirror_parents.pop() {
            if self.shared_class(c) {
                self.complete_pending_mirror_parent(c, parents);
            } else {
                kept.push((c, parents));
            }
        }
        self.pending_mirror_parents.extend(kept);
    }

    fn complete_pending_mirror_parent(&mut self, c: ClassId, mut parents: Vec<(TypeId, Span)>) {
        self.completing += 1;
        if let Some(m) = self.mirror_parent(c) {
            let span = self.syms.class(c).span;
            parents.push((self.types.class(m, &[]), span));
            self.syms.class_mut(c).desugared_parents = 1;
            self.set_parents(c, parents);
        }
        self.syms.class_mut(c).state().set(Completion::Done);
        self.completing -= 1;
    }

    /// The leading bases after the class itself that are classes `Desugar.classDef` gives
    /// (`ClassInfo::rule_prefix`), after the `post_typer` ones of the mirror parent.
    fn rule_prefix_of(&self, base: &[(ClassId, TypeId)], post_typer: u8) -> u8 {
        let given = base.iter().skip(1 + post_typer as usize).take(4).take_while(|&&(b, _)| self.is_desugared_parent(b) && !self.is_mirror_class(b)).count();
        post_typer + given as u8
    }

    /// The bases of the linearisation `base` that the mirror parent `desugared_parents` gave the
    /// class brings, first there (`ClassInfo::post_typer_bases`): `SyntheticMembers.addMirrorSupport`
    /// adds it after typing. None where a written parent brings a mirror's trait, which the
    /// typer sees.
    fn post_typer_bases_of(&self, parents: &[TypeId], written: usize, base: &[(ClassId, TypeId)]) -> u8 {
        let mirror_class = |t: &Self, p: TypeId| t.types.named_class(p).is_some_and(|k| t.is_mirror_class(k));
        if parents.len() <= written || !parents.last().is_some_and(|&p| mirror_class(self, p)) {
            return 0;
        }
        let brings_mirror = |t: &Self, p: TypeId| t.types.named_class(p).is_some_and(|k| t.syms.class(k).base_types.iter().any(|&(b, _)| t.is_mirror_class(b)));
        if parents[..written].iter().any(|&p| brings_mirror(self, p)) {
            return 0;
        }
        base.iter().skip(1).take_while(|&&(b, _)| self.is_mirror_class(b)).count() as u8
    }

    /// The names of the members of the classes `Desugar.classDef` gives
    /// (`Worker::rule_member_names`).
    /// Whether `c`'s own table has a name of a member of the classes `Desugar.classDef` gives,
    /// read off `own`, its names mask, first (`Worker::rule_member_names`, kept once those classes
    /// are complete).
    fn meets_rule_names(&mut self, c: ClassId, own: u64) -> bool {
        if self.rule_member_names.is_empty() {
            let (names, complete) = self.rule_class_member_names();
            if !complete {
                let info = self.syms.class(c);
                return names.iter().any(|&n| own & crate::symbols::name_bit(n) != 0 && info.members.contains_key(&n));
            }
            self.rule_member_names = names;
        }
        let info = self.syms.class(c);
        debug_assert!(info.base_types[1 + info.post_typer_bases as usize..1 + info.rule_prefix as usize].iter().all(|&(b, _)| self.syms.class(b).members.keys().all(|n| self.rule_member_names.contains(n))));
        self.rule_member_names.iter().any(|&n| own & crate::symbols::name_bit(n) != 0 && info.members.contains_key(&n))
    }

    fn rule_class_member_names(&mut self) -> (Vec<Name>, bool) {
        let classes = [self.b.product, self.b.equals, self.b.reflect_enum, self.java_serializable_class()];
        let mut names: Vec<Name> = Vec::new();
        for c in classes.into_iter().flatten() {
            names.extend(self.syms.class(c).members.keys().copied());
        }
        names.sort_unstable();
        names.dedup();
        (names, self.rule_names_complete())
    }

    /// Whether every class `Desugar.classDef` gives is complete.
    fn rule_names_complete(&self) -> bool {
        let classes = [self.b.product, self.b.equals, self.b.reflect_enum, self.java_serializable.flatten()];
        classes.into_iter().flatten().all(|c| self.syms.class(c).state() == Completion::Done)
    }

    /// What the walks passing over the classes `Desugar.classDef` gives (`rule_prefix`) take of
    /// them: top-level traits without parameters, statements, givens, exports, overloads, type
    /// members, nested classes, a self type or a target name, none of them native.
    pub(super) fn brings_walks_nothing(&mut self, b: ClassId) -> bool {
        let (plain, file) = {
            let info = self.syms.class(b);
            let plain = info.kind == ClassKind::Trait
                && matches!(info.owner, Owner::Package(_))
                && info.ctor.is_empty()
                && info.givens.is_empty()
                && !info.has_exports
                && !info.has_overloads
                && info.type_aliases.is_empty()
                && info.nested.is_empty()
                && info.declared_self.is_none()
                && info.js == JsKind::Scala;
            (plain, info.file)
        };
        plain && !self.trait_has_statements(b) && !self.file_declares_target_name(file)
    }

    /// `java.io.Serializable`, looked up once.
    pub(super) fn java_serializable_class(&mut self) -> Option<ClassId> {
        if let Some(found) = self.java_serializable {
            return found;
        }
        let found = self.class_at(&["java", "io", "Serializable"]);
        self.java_serializable = Some(found);
        found
    }

    pub(super) fn set_parents(&mut self, c: ClassId, parents: Vec<(TypeId, Span)>) {
        self.set_parents_of(c, parents, None)
    }

    /// Whether the first parent `p` of `c`, resolved to `t`, is a class the reference types ahead and refuses for
    /// its constructors (`parent_ahead_refused`): a generic class whose type as written leaves its type
    /// parameters.
    fn first_parent_refused_ahead(&mut self, c: ClassId, p: &'a ast::Parent, t: TypeId) -> bool {
        let t = self.deref_alias_canonical(t);
        let Type::Class(k, _) = self.types.get(self.types.strip_nested(t)) else { return false };
        let info = self.syms.class(k);
        if info.kind != ClassKind::Class || info.tparams.is_empty() || matches!(self.cur_ast().ty(p.ty), TyExpr::Apply(..)) {
            return false;
        }
        self.parent_ahead_refused(c, p, k)
    }

    /// `set_parents`, `refused_ahead` the clause of a first parent typed ahead and refused for its constructors
    /// (`parent_ahead_refused`): its type is an error's for the reference (`Namer.parentType`), which then asks
    /// nothing of the class against it: not whether it is final or sealed elsewhere (`checkedParentType`), nor,
    /// its later phases not run, the self types (`check_self_types`).
    pub(super) fn set_parents_of(&mut self, c: ClassId, parents: Vec<(TypeId, Span)>, refused_ahead: Option<Span>) {
        // A class linearised again: what `base_type` kept of it goes (dotty invalidates a
        // class's `baseTypeCache` when its parents change).
        if !self.syms.class(c).base_types.is_empty() {
            self.clear_base_caches();
        }
        let targs: Vec<TypeId> =
            self.syms.class(c).tparams.clone().iter().map(|&p| self.types.param(p)).collect();
        let self_ty = self.applied_class(c, &targs);
        let mut linearisations: Vec<ParentBases> = Vec::with_capacity(parents.len());
        let mut parent_types = Vec::new();
        let (file, kind, is_anon) = {
            let i = self.syms.class(c);
            (i.file, i.kind, i.kind == ClassKind::Anon)
        };
        let is_case_of_enum = kind == ClassKind::EnumCase;
        let mut superclass: Option<ClassId> = None;
        let mut trait_superclasses: Vec<(ClassId, ClassId, Span)> = Vec::new();
        let mut parent_failed = false;
        // The parents `desugared_parents` added, last: complete plain traits without type
        // arguments, every check below holding of them by construction, and their base types
        // their linearisation as they stand.
        let written = parents.len() - (self.syms.class(c).desugared_parents as usize).min(parents.len());
        for (i, (pt, span)) in parents.into_iter().enumerate() {
            if i >= written {
                if let Type::Class(pc, _) = self.types.get(pt) {
                    if self.syms.class(pc).state() == Completion::Done {
                        parent_types.push(pt);
                        linearisations.push(ParentBases::Of(pc));
                        continue;
                    }
                }
            }
            let pt = self.deref_alias_canonical(pt);
            parent_failed |= pt == ERROR;
            // A class nested in a class, through its prefix (`extends H.o.I`, an alias of it): its
            // base types are seen from the prefix, as dotty's `baseType` of a parent `TypeRef`.
            let (class_pt, prefix) = match self.types.get(pt) {
                Type::Nested(p, class) => (class, Some(p)),
                _ => (pt, None),
            };
            let Type::Class(pc, pargs) = self.types.get(class_pt) else {
                if pt == ANY && kind != ClassKind::Trait {
                    self.error(span, "Any does not have a constructor");
                } else if pt != ERROR && pt != ANY {
                    self.error(span, "a parent has to be a class or a trait");
                }
                continue;
            };
            // `AnyRef` as a parent (`new AnyRef { ... }`, `given AnyRef with ...`) adds nothing.
            if pc == self.b.any_ref {
                continue;
            }
            if pc == self.b.any_val {
                if kind == ClassKind::Class && !is_anon {
                    self.syms.class_mut(c).value_class = true;
                } else {
                    self.error(span, "only a class can extend AnyVal");
                }
                continue;
            }
            self.complete_class(pc);
            let pinfo = self.syms.class(pc);
            // A complete trait without type parameters, superclass, seal or private constructor
            // (`Product`, `Serializable`): every check below holds of it, and its base types are
            // its linearisation as they stand.
            let plain_trait = pinfo.kind == ClassKind::Trait
                && pinfo.tparams.is_empty()
                && pinfo.superclass.is_none()
                && pinfo.mods & (mods::SEALED | mods::PRIVATE_CTOR) == 0
                && pinfo.state() == Completion::Done;
            if plain_trait && prefix.is_none() && !self.is_partial_function(pc) {
                parent_types.push(pt);
                linearisations.push(ParentBases::Of(pc));
                continue;
            }
            let pinfo = self.syms.class(pc);
            // Nothing is emitted for a native JS class, so extending one costs no inheritance.
            let is_class = pinfo.kind == ClassKind::Class && pinfo.js != JsKind::Native;
            let allowed = matches!(pinfo.kind, ClassKind::Trait)
                || (pinfo.kind == ClassKind::Enum && is_case_of_enum)
                || pinfo.kind == ClassKind::Class;
            if !allowed {
                self.error(span, "this type cannot be extended");
                continue;
            }
            if pinfo.state() == Completion::InProgress {
                let msg = format!("Cyclic inheritance: {} extends itself", self.class_description(c));
                self.error(span, msg);
                continue;
            }
            if is_class {
                // A superclass typed ahead and refused is an error's type for the reference, of which it is not asked
                // whether it is final, or sealed elsewhere (below): the class keeps it, and its parent call is
                // refused where it is typed.
                match self.class_parent_problem(c, pc, !parent_types.is_empty()).filter(|_| refused_ahead != Some(span)) {
                    Some(problem) => {
                        let at = if problem.1 { self.syms.class(c).span } else { span };
                        self.error(at, problem.0);
                        continue;
                    }
                    None => superclass = Some(pc),
                }
            } else if pinfo.kind == ClassKind::Enum && is_case_of_enum && pinfo.superclass.is_some() {
                // The cases of an enum that extends a class are subclasses of the enum, which
                // passes its arguments on to that class.
                superclass = Some(pc);
            } else if let Some(sc) = self.syms.class(pc).superclass {
                trait_superclasses.push((pc, sc, span));
            }
            let pinfo = self.syms.class(pc);
            let (sealed, pfile) = (pinfo.mods & mods::SEALED != 0, pinfo.file);
            // A private primary constructor alone stays with its class and is told of here; every other
            // constructor is an alternative of the parent call or none (`construct_parent_now`). A trait calls
            // no constructor of the CLASS it extends: no creation is typed and nothing is asked; a trait
            // parent's constructor is asked of whatever extends it (dotty's `typedClassDef`: `ensureAccessible(
            // constr.termRef, superAccess = true)` where `psym.is(Trait)`). The place is the extending class's
            // super call: inside that class, whose constructor makes the call (`Frame::Ctor`), so that a
            // companion that extends its class reaches the private constructor.
            let no_call = self.syms.class(c).kind == ClassKind::Trait && pinfo.kind != ClassKind::Trait;
            if pinfo.mods & mods::PRIVATE_CTOR != 0 && pinfo.ctors.is_empty() && !no_call {
                self.env.frames.push(Frame::Ctor(c));
                let accessible = self.creation_accessible(pc, None, true);
                self.env.frames.pop();
                if !accessible {
                    self.refuse_ctor(pc, span);
                }
            }
            // A std class extending a sealed std class of another std file is a representation
            // the runtime gives the parent (`scala.runtime.TupleXXL` of `NonEmptyTuple`), not
            // one of its cases: no match is checked for it, so the children a program sees do
            // not depend on whether that file entered.
            let representation = sealed && pfile != file && self.source(file).is_std && self.source(pfile).is_std;
            if sealed && !representation {
                // The classes of one TASTy file are converted one at a time (`compile.rs`).
                // A sealed Java class is extended from another file (`checkedParentType`: `!pclazz.is(JavaDefined)`),
                // the subclass its child all the same.
                if pfile != file && !self.is_body_file(file) && refused_ahead != Some(span) && !self.is_java_class(pc) {
                    let msg = self.sealed_elsewhere_msg(pc);
                    self.error(span, msg);
                }
                if !is_anon && !self.syms.class(pc).children.contains(&c) {
                    if self.shared_class(pc) {
                        self.with_loader(|w| w.syms.class_mut(pc).children.push(c));
                    } else {
                        self.syms.class_mut(pc).children.push(c);
                    }
                }
            }
            parent_types.push(pt);
            let subst: Subst = self
                .syms
                .class(pc)
                .tparams
                .iter()
                .copied()
                .zip(self.types.items(pargs).iter().copied())
                .collect();
            // A parent without type arguments (`Product`, most traits) is its class's base types
            // as they stand, read where the linearisation merges them; one with arguments or
            // through a prefix is seen through them.
            if subst.is_empty() && prefix.is_none() {
                linearisations.push(ParentBases::Of(pc));
                continue;
            }
            let inherited: Vec<(ClassId, TypeId)> = self.syms.class(pc).base_types.clone();
            let mut seen: Vec<(ClassId, TypeId)> =
                if subst.is_empty() { inherited } else { inherited.into_iter().map(|(bc, bt)| (bc, self.types.subst(bt, &subst))).collect() };
            if let Some(p) = prefix {
                for (_, bt) in seen.iter_mut() {
                    *bt = self.outer_seen_from(*bt, p, pc);
                }
            }
            linearisations.push(ParentBases::Seen(seen));
        }
        if !trait_superclasses.is_empty() {
            superclass = self.superclass_with_traits(superclass, &trait_superclasses);
        }
        // The standard library picks the collection type of `SeqOps` through its first parent.
        let checked = linearisations.len() > 1 && !self.source(file).is_std;
        let (base, conflicting, merged) = self.linearise(c, self_ty, linearisations, checked);
        // One pass over the bases: a native JS one, the types they bring, a declared self type.
        let (mut has_native_base, mut inherits_types, mut self_typed) = (false, false, false);
        let mut inherits_exports = false;
        // `Product`, `Equals`, `Serializable` and `Enum` bring no native class, self type, type
        // member or nested class.
        // The mirror's traits `SyntheticMembers.addMirrorSupport` adds after typing lead them, which
        // no walk of the typer's reads (`ClassInfo::post_typer_bases`).
        let post_typer_bases = self.post_typer_bases_of(&parent_types, written, &base);
        let rule_prefix = self.rule_prefix_of(&base, post_typer_bases);
        debug_assert!(base[1 + post_typer_bases as usize..1 + rule_prefix as usize].iter().all(|&(b, _)| self.brings_walks_nothing(b)), "a class Desugar.classDef gives brings {} what a walk passing over it misses", self.class_path(c));
        // Whether no base declares an extension, which a member call not found reads before it
        // walks the bases for one (`instance_extension_owner`); the rule prefix's read apart.
        let mut no_inherited_extensions = base[1..1 + rule_prefix as usize].iter().all(|&(b, _)| self.syms.class(b).extensions.is_empty());
        for &(b, _) in &base[1 + rule_prefix as usize..] {
            let bi = self.syms.class(b);
            has_native_base |= bi.js == JsKind::Native;
            self_typed |= bi.declared_self.is_some();
            no_inherited_extensions &= bi.extensions.is_empty();
            inherits_exports |= bi.has_exports || bi.inherits_exports;
            inherits_types = inherits_types
                || !bi.type_aliases.is_empty()
                || bi.inherits_types
                || bi.nested.values().any(|&n| self.is_opaque_path_class(n))
                || (bi.kind != ClassKind::Object && !bi.nested.is_empty());
        }
        if let Some(parent) = superclass.filter(|_| kind != ClassKind::Trait) {
            if !self.syms.class(parent).subclasses.contains(&c) {
                if self.shared_class(parent) {
                    self.with_loader(|w| w.syms.class_mut(parent).subclasses.push(c));
                } else {
                    self.syms.class_mut(parent).subclasses.push(c);
                }
            }
        }
        let mut info = self.syms.class_mut(c);
        info.parents = parent_types;
        info.parent_failed = parent_failed;
        info.base_types = base;
        info.rule_prefix = rule_prefix;
        info.post_typer_bases = post_typer_bases;
        info.superclass = superclass;
        info.inherits_types = inherits_types;
        info.inherits_exports = inherits_exports;
        info.no_inherited_extensions = no_inherited_extensions;
        drop(info);
        self.note_meets(c, &merged);
        let mut info = self.syms.class_mut(c);
        if has_native_base && info.js == JsKind::Scala {
            info.js = JsKind::Object;
        }
        if let Some(declared) = info.declared_self {
            info.this_type = Some(self.types.inter(self_ty, declared));
        }
        if info.base_types.len() > 1 {
            // The implementations of the deferred givens the class inherits are its declarations
            // before its members meet the inherited ones.
            self.enter_deferred_implementations(c);
            self.mark_members_meeting_inherited(c);
            // A base that declares no self type asks nothing of `c`'s; a class declaring a self
            // type of its own is checked once that is resolved (`complete_class_def`), which comes
            // after its parents.
            if self_typed && !self.self_type_pending(c) && refused_ahead.is_none() {
                self.check_self_types(c);
            }
        }
        if checked && !conflicting {
            self.check_conflicting_members(c);
        }
    }

    /// Whether `c` declares a self type its completion has not resolved yet.
    fn self_type_pending(&self, c: ClassId) -> bool {
        let info = self.syms.class(c);
        if info.declared_self.is_some() {
            return false;
        }
        let Some(d) = info.def else { return false };
        matches!(&self.ast(info.file).def(d).kind, crate::ast::DefKind::Class(cls) if cls.self_type.is_some())
    }

    /// scalac's E058: what `this` is in `c` has to conform to the self type each parent
    /// declares, under the type arguments `c` gives it.
    fn check_self_types(&mut self, c: ClassId) {
        // Most classes have no ancestor that declares a self type: told without a copy.
        if !self.syms.class(c).base_types[1..].iter().any(|&(b, _)| self.syms.class(b).declared_self.is_some()) {
            return;
        }
        let this = self.syms.this_type(c);
        let bases: Vec<(ClassId, TypeId)> = self.met_base_types(c)[1..].to_vec();
        for (b, bt) in bases {
            let Some(declared) = self.syms.class(b).declared_self else { continue };
            let subst = self.owner_subst(bt);
            let required = self.types.subst(declared, &subst);
            // Seen from `c`'s `this`, as dotty's `checkSelfAgainstParents` sees the parent's
            // self type (`asSeenFrom(cls.thisType, parent)`): an outer class's `this` in it is
            // the one `c` is nested in.
            let required = if self.types.has_paths(required) {
                let prefix = self.this_prefix(c);
                self.as_seen_from(required, prefix, c)
            } else {
                required
            };
            let mark = self.snapshot();
            let ok = self.is_sub(this, required);
            self.rollback(&mark);
            if !ok {
                let (span, is_anon) = {
                    let i = self.syms.class(c);
                    (i.span, i.kind == ClassKind::Anon)
                };
                // An anonymous class is described by its parents, as scalac describes it.
                let described = if is_anon {
                    let parents: Vec<String> = self.syms.class(c).parents.clone().iter().map(|&p| self.show(p)).collect();
                    format!("Object with {} {{...}}", parents.join(" with "))
                } else {
                    self.name_str(self.syms.class(c).name)
                };
                let owner = if is_anon { format!("anonymous class {}", described) } else { self.class_description(c) };
                self.self_type_refused(&described, &owner, required, b, span, false);
                return;
            }
        }
    }

    /// scalac's E058 in its words: the self type `described` of `owner` is not the self type `required` of the
    /// parent `b`. `yields`: the record gives way where an error already stands at its place
    /// (`Worker::error_yielding_by`): the empty-bodied anonymous class's, told at the creation where its other
    /// refusals are.
    pub(super) fn self_type_refused(&mut self, described: &str, owner: &str, required: TypeId, b: ClassId, span: Span, yields: bool) {
        let msg = format!(
            "illegal inheritance: self type {} of {} does not conform to self type {} of parent {}",
            described,
            owner,
            self.show(required),
            self.class_description(b)
        );
        if yields {
            self.error_yielding_by(crate::source::Group::RefChecks, span, msg);
        } else {
            self.error_by(crate::source::Group::RefChecks, span, msg);
        }
    }

    /// Why `c` cannot have the class `pc` as a parent, and whether the message belongs to `c`
    /// rather than to the parent clause.
    #[cold]
    fn class_parent_problem(&mut self, c: ClassId, pc: ClassId, has_earlier_parent: bool) -> Option<(String, bool)> {
        let (kind, is_case) = {
            let i = self.syms.class(c);
            (i.kind, i.mods & mods::CASE != 0)
        };
        let parent = self.class_description(pc);
        if has_earlier_parent {
            return Some((format!("{} is not a trait", parent), false));
        }
        if kind == ClassKind::EnumCase {
            return Some(("an enum case cannot extend a class".to_string(), false));
        }
        if self.final_for_subclasses(pc) {
            return Some((format!("{} cannot extend final {}", self.class_description(c), parent), true));
        }
        let case_ancestor = is_case
            .then(|| self.syms.class(pc).base_types.iter().map(|&(b, _)| b).find(|&b| {
                let i = self.syms.class(b);
                i.kind == ClassKind::Class && i.mods & mods::CASE != 0
            }))
            .flatten();
        if let Some(ancestor) = case_ancestor {
            let msg = format!(
                "case {} has case ancestor {}, but case-to-case inheritance is prohibited",
                self.class_description(c),
                self.class_description(ancestor)
            );
            return Some((msg, false));
        }
        None
    }

    /// scalac's E112 in its words.
    pub(super) fn sealed_elsewhere_msg(&self, pc: ClassId) -> String {
        format!("Cannot extend sealed {} in a different source file", self.class_description(pc))
    }

    /// Whether no class may extend `pc` (`Namer.checkedParentType`'s `pclazz.is(Final)`): a final class, and a
    /// value class, which the reference makes final where it is defined.
    pub(super) fn final_for_subclasses(&self, pc: ClassId) -> bool {
        let info = self.syms.class(pc);
        info.mods & mods::FINAL != 0 || info.value_class
    }

    /// Whether the sealed `pc` is of another source file than the site's (`UnableToExtendSealedClass`:
    /// `pclazz.associatedFile != cls.associatedFile`, a Java sealed class apart: Namer.scala 1691-1693): by the
    /// sources' paths, a source's package blocks being files of their own here.
    pub(super) fn sealed_in_another_source(&self, pc: ClassId) -> bool {
        let pinfo = self.syms.class(pc);
        pinfo.mods & mods::SEALED != 0 && !self.is_java_class(pc) && self.source(pinfo.file).path != self.source(self.env.file).path
    }

    /// A trait that extends a class hands that class on as the superclass of whatever mixes the
    /// trait in, and the superclass the class names itself has to derive from it.
    #[cold]
    fn superclass_with_traits(
        &mut self,
        explicit: Option<ClassId>,
        of_traits: &[(ClassId, ClassId, Span)],
    ) -> Option<ClassId> {
        let derives = |t: &Self, sub: ClassId, sup: ClassId| t.syms.class(sub).base_types.iter().any(|&(b, _)| b == sup);
        let mut superclass = explicit;
        for &(tr, sc, span) in of_traits {
            match superclass {
                Some(current) if derives(self, current, sc) => {}
                Some(current) if explicit.is_none() && derives(self, sc, current) => superclass = Some(sc),
                Some(current) => {
                    let msg = format!(
                        "illegal trait inheritance: super{} does not derive from {}'s super{}",
                        self.class_description(current),
                        self.class_description(tr),
                        self.class_description(sc)
                    );
                    self.error_by(crate::source::Group::PostTyper, span, msg);
                }
                None => superclass = Some(sc),
            }
        }
        superclass
    }

    /// Flags the methods of `c` whose name an ancestor has a method for. Whether such a member
    /// overrides the inherited one or is overloaded with it takes their signatures, which the
    /// first lookup compares (`Worker::merge_inherited`). The standard library hides an inherited
    /// method by name unless that one is overloaded.
    pub(super) fn mark_members_meeting_inherited(&mut self, c: ClassId) {
        let file = self.syms.class(c).file;
        let is_std = self.source(file).is_std;
        let in_jar = self.in_jar(file);
        let info = self.syms.class(c);
        let inherits_overloads = info.base_types[1 + info.rule_prefix as usize..].iter().any(|&(b, _)| self.syms.class(b).has_overloads);
        self.syms.class_mut(c).has_overloads |= inherits_overloads;
        // Names that no base has meet nothing: a class whose names mask shares no bit with the
        // bases' after the leading classes `Desugar.classDef` gives (`rule_prefix`), nor any name
        // with those classes' few members, has no member to mark.
        let (own, others, prefix) = {
            let info = self.syms.class(c);
            let prefix = 1 + info.rule_prefix as usize;
            (info.names_mask, info.base_types[prefix..].iter().fold(0, |m, &(b, _)| m | self.syms.class(b).names_mask), prefix)
        };
        if own & others == 0 {
            if prefix == 1 {
                return;
            }
            if !self.meets_rule_names(c, own) {
                return;
            }
        }
        let mut inherited: Option<super::check::BaseNames> = Some(self.base_member_names(c));
        for i in 0..self.syms.class(c).member_order.len() {
            let info = self.syms.class(c);
            let m = info.member_order[i];
            let (kind, name) = (self.syms.sym(m).kind, self.syms.sym(m).name);
            // A val meets what it implements only where an ancestor overloads the name, or a method
            // of the name that takes parameters (which it does not implement; dotty's
            // `Signature.matchDegree`): the other alternatives are members of `c` next to it.
            let value = matches!(kind, SymKind::Val | SymKind::Var);
            if kind != SymKind::Def && !value {
                continue;
            }
            // A name none of the bases has meets nothing there (the bases' names gathered once).
            if !inherited.get_or_insert_with(|| self.base_member_names(c)).has(name) {
                continue;
            }
            // A method meets an inherited value of its name too, which it overloads unless their
            // parameters agree (dotty's `membersNamed` keeps every member no other matches).
            let entries: Vec<SymId> = self.syms.class(c).base_types[1..].iter().filter_map(|&(b, _)| self.syms.class(b).members.get(&name).copied()).collect();
            let mut meets = false;
            for p in entries {
                meets = match self.syms.sym(p).kind {
                    SymKind::Overloaded(_) => !value || inherits_overloads,
                    SymKind::Def if value => (!is_std || in_jar) && self.declares_parameters(p),
                    SymKind::Def => !is_std || in_jar,
                    SymKind::Val | SymKind::Var | SymKind::Given => (!is_std || in_jar) && kind == SymKind::Def,
                    _ => false,
                };
                if meets {
                    break;
                }
            }
            let info = self.syms.class(c);
            if meets {
                let entry = info.members[&name];
                let mut flags = self.syms.sym_mut(entry);
                flags.meets_inherited = true;
                flags.merge_pending = true;
                if is_std && !in_jar {
                    self.unsettled_std_entries.push((c, entry));
                    // A std class completed after the final pass (a class nested in one the
                    // reach checks, an anonymous class of a std body typed on demand) has its
                    // entries named once no completion is under way, as a std file entered
                    // after it has: before the reach meets the class and marks its members by
                    // the names they go by. A check that only reports reads no output name and
                    // leaves them to their first use (`emits_bodies`).
                    if self.alternatives_named && self.emits_bodies {
                        self.late_naming_from.get_or_insert(self.syms.overloads.len());
                    }
                }
            }
        }
    }

    /// SLS 5.1.2: `L(C) = C, L(Pn) +: ... +: L(P1)`, where a class named on both sides keeps
    /// the place it has on the right. The result is the order in which members are looked up,
    /// and whether one class was inherited at two types.
    pub(super) fn linearise(
        &mut self,
        c: ClassId,
        self_ty: TypeId,
        parents: Vec<ParentBases>,
        checked: bool,
    ) -> (Vec<(ClassId, TypeId)>, bool, Vec<(ClassId, TypeId)>) {
        let bases_of = |t: &Self, lin: &'_ ParentBases| -> usize {
            match lin {
                ParentBases::Of(k) => t.syms.class(*k).base_types.len(),
                ParentBases::Seen(v) => v.len(),
            }
        };
        let mut base: Vec<(ClassId, TypeId)> = Vec::with_capacity(1 + parents.iter().map(|lin| bases_of(self, lin)).sum::<usize>());
        base.push((c, self_ty));
        for lin in parents.iter().rev() {
            match lin {
                ParentBases::Of(k) => base.extend_from_slice(&self.syms.class(*k).base_types),
                ParentBases::Seen(v) => base.extend_from_slice(v),
            }
        }
        // The linearisation of a single parent names no class twice.
        if parents.len() < 2 {
            return (base, false, Vec::new());
        }
        let mut conflict = None;
        // The instances of an ancestor the linearisation drops for another, which `merge_base_instances`
        // meets with the one it keeps.
        let mut merged = Vec::new();
        let mut i = 1;
        while i < base.len() {
            let (bc, bt) = base[i];
            match base[i + 1..].iter().find(|&&(x, _)| x == bc) {
                Some(&(_, later)) => {
                    if !self.same_type(later, bt) {
                        // A conflict, which a class that is no trait may not have, is met too: the instances'
                        // intersection (`base_type_of`).
                        if self.conflicting_instantiations(bc, bt, later) {
                            conflict.get_or_insert((bt, later));
                        }
                        if !merged.contains(&(bc, bt)) {
                            merged.push((bc, bt));
                        }
                    }
                    base.remove(i);
                }
                None => i += 1,
            }
        }
        let Some((a, b)) = conflict.filter(|_| checked && self.syms.class(c).kind != ClassKind::Trait) else {
            return (base, false, merged);
        };
        if !self.types.contains_error(a) && !self.types.contains_error(b) {
            let (span, file) = (self.syms.class(c).span, self.syms.class(c).file);
            let msg =
                format!("{} has conflicting base types {} and {}", self.class_description(c), self.show(b), self.show(a));
            self.diags.error(file, span, msg);
        }
        (base, true, merged)
    }

    /// Records whether a base of `c` is met from several parents' instances, its own (`merged`, what `linearise`
    /// dropped for another instance) or a parent's: `base_type_of` folds those, the others are the record's.
    pub(super) fn note_meets(&mut self, c: ClassId, merged: &[(ClassId, TypeId)]) {
        // The parents as `set_parents` keeps them, dealiased: a class, or a class through a prefix.
        let meets = !merged.is_empty()
            || self.syms.class(c).parents.iter().any(|&p| {
                let class = match self.types.get(p) {
                    Type::Nested(_, x) => x,
                    _ => p,
                };
                matches!(self.types.get(class), Type::Class(pc, _) if self.syms.class(pc).meets_in_bases)
            });
        if meets {
            if self.shared_class(c) {
                self.with_loader(|w| w.syms.class_mut(c).meets_in_bases = true);
            } else {
                self.syms.class_mut(c).meets_in_bases = true;
            }
        }
    }

    /// dotty's `baseTypeOf` of class `c` for its ancestor `bc`: the meet of what its parents give for it
    /// (`foldGlb` over the parents, `meet_instances`), computed when asked and kept per class and ancestor
    /// (`baseTypeCache`). A class none of whose bases is met (`meets_in_bases`) has the linearisation's record,
    /// which is that meet. A meet that would compare classes under completion, from inside the completion of `c`
    /// or of a class it names, is not made: the first parent's instance answers, kept by no one, and the next
    /// ask after the completions meets them (dotty's completers give such a class its temporary info).
    pub(super) fn base_type_of(&mut self, c: ClassId, bc: ClassId) -> Option<TypeId> {
        let info = self.syms.class(c);
        let i = info.base_types.iter().position(|&(b, _)| b == bc)?;
        let recorded = info.base_types[i].1;
        if i == 0 || !info.meets_in_bases {
            return Some(recorded);
        }
        // The memo is this view's (`ViewMemos`): the loader's lock holder's apart from the worker's
        // own outside the lock, each holding the types its view reads.
        if let Some(&kept) = self.class_base_memo.get(&(c, bc)) {
            return Some(kept);
        }
        let done = self.syms.class_cells.get(c.0) == Completion::Done;
        let parents = self.syms.class(c).parents.clone();
        let mut met: Option<TypeId> = None;
        let mut settled = done;
        for p in parents {
            let Some(inst) = self.parent_base_instance(p, bc) else { continue };
            met = Some(match met {
                None => inst,
                Some(m) if self.same_type(m, inst) => m,
                Some(m) => {
                    if self.instances_settle(c, done, m) && self.instances_settle(c, done, inst) {
                        self.meet_instances(bc, m, inst)
                    } else {
                        settled = false;
                        m
                    }
                }
            });
        }
        let t = met.unwrap_or(recorded);
        if settled {
            self.class_base_memo.insert((c, bc), t);
        }
        Some(t)
    }

    /// `c`'s linearisation with each base's instance as `base_type_of` gives it (the record where no base is met).
    pub(super) fn met_base_types(&mut self, c: ClassId) -> Vec<(ClassId, TypeId)> {
        let bases = self.syms.class(c).base_types.clone();
        if !self.syms.class(c).meets_in_bases {
            return bases;
        }
        (0..bases.len()).map(|i| (bases[i].0, self.base_instance_at(c, i))).collect()
    }

    /// `c`'s base type at index `i` of its linearisation: the record, or `base_type_of`'s where a base is met.
    pub(super) fn base_instance_at(&mut self, c: ClassId, i: usize) -> TypeId {
        let info = self.syms.class(c);
        let (b, bt) = info.base_types[i];
        if i == 0 || !info.meets_in_bases {
            return bt;
        }
        self.base_type_of(c, b).unwrap_or(bt)
    }

    /// Whether the classes instance `t` names may be compared for a meet of `c`'s: each complete, or completed now
    /// where `c` is (a subclass of `c` named in a parent's arguments completes after it), none under completion.
    fn instances_settle(&mut self, c: ClassId, done: bool, t: TypeId) -> bool {
        let mut named = Vec::new();
        self.named_classes(t, &mut named);
        for k in named {
            if k == c {
                continue;
            }
            if done && self.syms.class_cells.get(k.0) == Completion::NotStarted {
                self.complete_class(k);
            }
            if self.syms.class_cells.get(k.0) != Completion::Done {
                return false;
            }
        }
        true
    }

    /// The classes `t` names, its arguments' included.
    fn named_classes(&self, t: TypeId, out: &mut Vec<ClassId>) {
        match self.types.get(t) {
            Type::Class(k, args) => {
                out.push(k);
                for &a in self.types.items(args) {
                    self.named_classes(a, out);
                }
            }
            Type::Ctor(k) => out.push(k),
            Type::Lambda(_, body) => self.named_classes(body, out),
            Type::Inter(a, b) | Type::Union(a, b, _) | Type::Nested(a, b) | Type::BoundedWild(a, b) => {
                self.named_classes(a, out);
                self.named_classes(b, out);
            }
            _ => {}
        }
    }

    /// A parent's base type for `bc` (dotty's `baseTypeOf` of the parent), seen through its arguments and its
    /// prefix as `set_parents` sees them.
    pub(super) fn parent_base_instance(&mut self, p: TypeId, bc: ClassId) -> Option<TypeId> {
        let p = self.deref_alias(p);
        let (class_p, prefix) = match self.types.get(p) {
            Type::Nested(q, x) => (x, Some(q)),
            _ => (p, None),
        };
        let Type::Class(pc, pargs) = self.types.get(class_p) else { return None };
        let entry = self.base_type_of(pc, bc)?;
        let subst: Subst = self.syms.class(pc).tparams.iter().copied().zip(self.types.items(pargs).iter().copied()).collect();
        let mut t = if subst.is_empty() { entry } else { self.types.subst(entry, &subst) };
        if let Some(q) = prefix {
            t = self.outer_seen_from(t, q, pc);
        }
        Some(t)
    }

    /// The meet of two instances `a` and `b` of class `bc` (dotty's `distributeAnd` and `glbArgs`): a covariant
    /// argument their glb, a contravariant one their lub, an invariant one the same in both or, either a
    /// wildcard, the bounds of both (`lo | lo`, `hi & hi`). An invariant argument that differs leaves no joint
    /// instance (`glbArgs`'s `NoType`), and the meet is the two instances' intersection (`glb`'s `AndType`), which
    /// `linearise` reports for a class that is no trait. Through one prefix, the meet of what it selects.
    fn meet_instances(&mut self, bc: ClassId, a: TypeId, b: TypeId) -> TypeId {
        if a == b {
            return a;
        }
        match (self.types.get(a), self.types.get(b)) {
            (Type::Nested(p, x), Type::Nested(q, y)) if self.same_type(p, q) => {
                let met = self.meet_instances(bc, x, y);
                return if met == x { a } else { self.types.mk(Type::Nested(p, met)) };
            }
            (Type::Class(_, aargs), Type::Class(_, bargs)) => {
                let mut args: Vec<TypeId> = self.types.items(aargs).to_vec();
                let others: Vec<TypeId> = self.types.items(bargs).to_vec();
                let tparams = self.syms.class(bc).tparams.clone();
                let mut changed = false;
                for (k, &p) in tparams.iter().enumerate() {
                    if k >= args.len() || k >= others.len() || args[k] == others[k] {
                        continue;
                    }
                    let (x, y) = (args[k], others[k]);
                    let variance = self.syms.tparam(p).variance;
                    let met = match variance {
                        1 => self.glb_arg(x, y),
                        -1 => self.lub_arg(x, y),
                        _ if self.types.is_wild(x) || self.types.is_wild(y) => {
                            let (xl, xh) = self.wild_bounds(x);
                            let (yl, yh) = self.wild_bounds(y);
                            let lo = self.types.soft_union(xl, yl);
                            let hi = self.types.inter(xh, yh);
                            self.types.bounded_wild(lo, hi)
                        }
                        _ if self.is_same(x, y) => x,
                        _ => return self.types.inter(a, b),
                    };
                    if met != x {
                        args[k] = met;
                        changed = true;
                    }
                }
                if changed { self.types.class(bc, &args) } else { a }
            }
            _ => a,
        }
    }

    /// dotty's `glb` of two arguments: the one that conforms to the other (`dropIfSuper`), else their
    /// intersection, which of two type constructors of one arity is the lambda over their applications'
    /// (`liftIfHK`: `[X] =>> F[X] & G[X]`).
    fn glb_arg(&mut self, x: TypeId, y: TypeId) -> TypeId {
        if self.frozen_sub(x, y) {
            return x;
        }
        if self.frozen_sub(y, x) {
            return y;
        }
        match (self.ctor_arity(x), self.ctor_arity(y)) {
            (None, None) => self.types.inter(x, y),
            (Some(n), Some(m)) if n == m && n > 0 => {
                let ps: Vec<TypeId> = (0..n)
                    .map(|i| {
                        let name = self.interner.intern(&format!("X{}", i));
                        let p = self.syms.new_tparam(name, 0);
                        self.types.param(p)
                    })
                    .collect();
                let fx = self.applied_ctor(x, &ps);
                let gy = self.applied_ctor(y, &ps);
                let body = self.types.inter(fx, gy);
                let l = self.types.list(&ps);
                self.types.mk(Type::Lambda(l, body))
            }
            _ => x,
        }
    }

    /// dotty's `lub` of two arguments: the one the other conforms to (`mergeIfSuper`), else their union.
    fn lub_arg(&mut self, x: TypeId, y: TypeId) -> TypeId {
        if self.frozen_sub(x, y) {
            return y;
        }
        if self.frozen_sub(y, x) {
            return x;
        }
        self.types.soft_union(x, y)
    }

    /// An argument's bounds: a wildcard's, a type's itself for both.
    fn wild_bounds(&self, t: TypeId) -> (TypeId, TypeId) {
        match self.types.get(t) {
            Type::Wild => (NOTHING, ANY),
            Type::BoundedWild(lo, hi) => (lo, hi),
            _ => (t, t),
        }
    }

    /// The parameters a type constructor takes; none for a proper type.
    fn ctor_arity(&self, t: TypeId) -> Option<usize> {
        match self.types.get(t) {
            Type::Ctor(k) => Some(self.class_arity(k)),
            Type::Lambda(ps, _) => Some(self.types.items(ps).len()),
            _ => None,
        }
    }

    /// Two instantiations of one generic ancestor conflict where an invariant parameter differs;
    /// the arguments of a variant one would meet in their glb or lub.
    fn conflicting_instantiations(&mut self, c: ClassId, a: TypeId, b: TypeId) -> bool {
        // An inner class through two prefixes that are not one path (`H.a.I` and `H.b.I`):
        // dotty's base type is their intersection, a `HasProblemBase` (`CheckRealizable`).
        let (a, b) = match (self.types.get(a), self.types.get(b)) {
            (Type::Nested(p, x), Type::Nested(q, y)) => {
                if p != q && !self.is_same(p, q) {
                    return true;
                }
                (x, y)
            }
            (Type::Nested(..), _) | (_, Type::Nested(..)) => return true,
            _ => (a, b),
        };
        let (Type::Class(_, aa), Type::Class(_, ba)) = (self.types.get(a), self.types.get(b)) else { return false };
        let tparams = self.syms.class(c).tparams.clone();
        let (aa, ba) = (self.types.items(aa).to_vec(), self.types.items(ba).to_vec());
        tparams
            .iter()
            .zip(aa.iter().zip(&ba))
            .any(|(&p, (&x, &y))| self.syms.tparam(p).variance == 0 && x != y && !self.is_same(x, y))
    }

    /// Whether two of the bases of `c` have members of one name (with their extensions when
    /// `extensions` holds), without which no pair of inherited members is there to check (a case
    /// class over one trait, `Product` and `Serializable`). A class with many members is taken to.
    pub(super) fn bases_share_a_name(&self, c: ClassId, extensions: bool) -> bool {
        let info = self.syms.class(c);
        // Bases whose names masks share no bit, no two of them, share no name. The leading
        // classes `Desugar.classDef` gives (`rule_prefix`) are one lineage, `Product` over
        // `Equals`, whose names they may share: their masks are taken as one.
        let prefix = 1 + info.rule_prefix as usize;
        let mut seen = info.base_types[1..prefix].iter().fold(0, |m, &(b, _)| m | self.syms.class(b).names_mask);
        if info.base_types[prefix..].iter().all(|&(b, _)| {
            let mask = self.syms.class(b).names_mask;
            let apart = seen & mask == 0;
            seen |= mask;
            apart
        }) {
            return false;
        }
        if info.desugared_parents > 0 && info.parents.len() <= info.desugared_parents as usize + 1 {
            return self.parents_share_a_name(c, extensions);
        }
        // Bases whose names masks share no bit share no name: no two of the others, and none of
        // them with the desugared parents.
        let (mut seen, mut sugared, mut meets, mut d) = (0u64, 0u64, false, 0);
        for &(b, _) in info.base_types.iter().skip(1) {
            let mask = self.syms.class(b).names_mask;
            if d < 4 && self.is_desugared_parent(b) {
                d += 1;
                sugared |= mask;
                continue;
            }
            meets |= seen & mask != 0;
            seen |= mask;
        }
        if !meets && seen & sugared == 0 {
            return false;
        }
        let mut named = [(Name(0), 0u32); 64];
        let mut n = 0;
        // The parents `Desugar.classDef` gives (`Product` with `Equals`, `Serializable`, `Enum`) share
        // no name in a way either walk acts on: one extends the other, or holds no member, and
        // all are the std's. Only the other bases' names are collected, each also looked up in
        // theirs.
        let mut desugared: [ClassId; 4] = [c; 4];
        let mut d = 0;
        for (i, &(b, _)) in info.base_types.iter().enumerate().skip(1) {
            if d < desugared.len() && self.is_desugared_parent(b) {
                desugared[d] = b;
                d += 1;
                continue;
            }
            let bi = self.syms.class(b);
            let own = if extensions { &bi.extensions[..] } else { &[] };
            if n + bi.member_order.len() + own.len() > named.len() {
                return true;
            }
            for &m in bi.member_order.iter().chain(own) {
                named[n] = (self.syms.sym(m).name, i as u32);
                n += 1;
            }
        }
        let named = &mut named[..n];
        let in_desugared = |name: Name| {
            desugared[..d].iter().any(|&k| {
                let ki = self.syms.class(k);
                let own = if extensions { &ki.extensions[..] } else { &[] };
                ki.member_order.iter().chain(own).any(|&m| self.syms.sym(m).name == name)
            })
        };
        if named.iter().any(|&(name, _)| in_desugared(name)) {
            return true;
        }
        named.sort_unstable();
        named.windows(2).any(|w| w[0].0 == w[1].0 && w[0].1 != w[1].1)
    }

    /// `bases_share_a_name` of a class with one written parent at most beside those
    /// `Desugar.classDef` gives: a pair of members of two bases of one parent is handled by that
    /// parent, which derives from both owners (dotty's `OverridingPairs.isHandledByParent`), so
    /// only a name in the bases of two parents is left. Each base is taken with the first parent
    /// that has it.
    fn parents_share_a_name(&self, c: ClassId, extensions: bool) -> bool {
        let info = self.syms.class(c);
        let mut parents = [c; 4];
        if info.parents.len() > parents.len() {
            return true;
        }
        for (k, &p) in info.parents.iter().enumerate() {
            let class_ty = match self.types.get(p) {
                Type::Nested(_, class) => class,
                _ => p,
            };
            let Type::Class(pc, _) = self.types.get(class_ty) else { return true };
            parents[k] = pc;
        }
        let parents = &parents[..info.parents.len()];
        // Parents whose bases' names masks share no bit share no name.
        let mut full = [0u64; 4];
        for (k, &p) in parents.iter().enumerate() {
            full[k] = self.syms.class(p).base_types.iter().fold(0, |m, &(b, _)| m | self.syms.class(b).names_mask);
        }
        let full = &full[..parents.len()];
        if !(0..full.len()).any(|i| (i + 1..full.len()).any(|j| full[i] & full[j] != 0)) {
            return false;
        }
        // The bases that have members, each with the parent it is taken with.
        let mut holders = [(c, 0u32); 8];
        let mut n = 0;
        for &(b, _) in &info.base_types[1..] {
            let bi = self.syms.class(b);
            if bi.member_order.is_empty() && (!extensions || bi.extensions.is_empty()) {
                continue;
            }
            let Some(g) = parents.iter().position(|&p| p == b || self.syms.class(p).base_types.iter().any(|&(x, _)| x == b)) else {
                return true;
            };
            if n == holders.len() {
                return true;
            }
            holders[n] = (b, g as u32);
            n += 1;
        }
        let holders = &holders[..n];
        if holders.iter().all(|&(_, g)| g == holders[0].1) {
            return false;
        }
        // Two groups share a name only where their names masks share its bit.
        let mut masks = [0u64; 4];
        for &(b, g) in holders {
            masks[g as usize] |= self.syms.class(b).names_mask;
        }
        let masks = &masks[..parents.len()];
        if !(0..masks.len()).any(|i| (i + 1..masks.len()).any(|j| masks[i] & masks[j] != 0)) {
            return false;
        }
        let mut named = [(Name(0), 0u32); 64];
        let mut n = 0;
        for &(b, g) in holders {
            let bi = self.syms.class(b);
            let own = if extensions { &bi.extensions[..] } else { &[] };
            if n + bi.member_order.len() + own.len() > named.len() {
                return true;
            }
            for &m in bi.member_order.iter().chain(own) {
                named[n] = (self.syms.sym(m).name, g);
                n += 1;
            }
        }
        let named = &mut named[..n];
        named.sort_unstable();
        named.windows(2).any(|w| w[0].0 == w[1].0 && w[0].1 != w[1].1)
    }

    /// Two ancestors that define one concrete member: the earlier one in the linearisation has
    /// to override it, and override a member both inherit, unless the class defines it itself.
    /// A pair that a direct parent inherits as well was checked with that parent. Two methods
    /// conflict only if they take the same parameters, which is known once signatures can be
    /// completed (`check_inherited_conflicts`); with different ones the name is overloaded in
    /// `c`, which gets an entry that joins the alternatives of the two ancestors.
    #[cold]
    fn check_conflicting_members(&mut self, c: ClassId) {
        for (name, first, second, marked) in self.join_inherited_members(c) {
            // A member the rule gives the class is its own, which overrides both.
            if self.record_synthesizes(c, name) {
                continue;
            }
            // A value takes part as a method does: whether it is one member with the other side's
            // is `inherited_members_match`'s (a value and a method of parameters are two).
            let is_member = |t: &Self, k: ClassId| {
                let entry = t.syms.sym(t.syms.class(k).members[&name]);
                matches!(entry.kind, SymKind::Def | SymKind::Overloaded(_) | SymKind::Val | SymKind::Var)
            };
            // A given whose right-hand side is written `deferred` is abstract if that names the
            // marker, which its signature's completion decides (`Worker::is_deferred_given`).
            let candidate = |t: &Self, k: ClassId| t.deferred_candidate(t.syms.class(k).members[&name]);
            if (is_member(self, first) && is_member(self, second)) || candidate(self, first) || candidate(self, second) {
                self.inherited_pairs.push((c, name, first, second, marked));
            } else {
                self.report_conflicting_members(c, name, first, second, marked);
            }
        }
    }

    /// The walk over the bases of `c` for the names two of its unrelated ancestors define and `c`
    /// does not: such a name is overloaded in `c`, which gets the entry that joins the ancestors'
    /// alternatives. What it returns is the pairs of ancestors with a concrete member of one name,
    /// each with whether the earlier one's is marked `override`: `check_conflicting_members`
    /// checks them for a written class; a class an expansion copies takes the entries alone
    /// (`Copier::copy_info`).
    #[cold]
    pub(super) fn join_inherited_members(&mut self, c: ClassId) -> Vec<(Name, ClassId, ClassId, bool)> {
        if !self.bases_share_a_name(c, false) {
            return Vec::new();
        }
        let bases: Vec<ClassId> = self.syms.class(c).base_types.iter().skip(1).map(|&(b, _)| b).collect();
        let direct: Vec<ClassId> = self.syms.class(c).parents.clone().iter().filter_map(|&p| self.class_of(p)).collect();
        let extends = |t: &Self, sub: ClassId, sup: ClassId| t.syms.class(sub).base_types.iter().any(|&(x, _)| x == sup);
        let mut seen: crate::intern::FxMap<Name, ClassId> = Default::default();
        let mut first_method: crate::intern::FxMap<Name, (ClassId, SymId)> = Default::default();
        let mut joined: Vec<SymId> = Vec::new();
        let mut conflicts: Vec<(Name, ClassId, ClassId, bool)> = Vec::new();
        for &b in &bases {
            for m in self.syms.class(b).member_order.clone() {
                let info = self.syms.sym(m);
                // A concrete var's setter goes with its var, which a conflict names (scalac's
                // "other members with override errors" lists the setter beside it).
                if info.mods & mods::PRIVATE != 0 || super::setters::is_concrete_setter(&self.syms, m) {
                    continue;
                }
                let name = info.name;
                // A value beside methods of its name in another ancestor is one more alternative of
                // the joined entry, where their parameters tell them apart.
                if matches!(info.kind, SymKind::Def | SymKind::Val | SymKind::Var) {
                    match first_method.get(&name) {
                        None => {
                            first_method.insert(name, (b, m));
                        }
                        Some(&(first, like)) => {
                            let apart = first != b && !extends(self, first, b);
                            if apart && !self.syms.class(c).members.contains_key(&name) && !joined.contains(&like) {
                                joined.push(like);
                            }
                        }
                    }
                }
                if self.is_abstract_member(m) {
                    continue;
                }
                let Some(&earlier) = seen.get(&name) else {
                    seen.insert(name, b);
                    continue;
                };
                if earlier == b || conflicts.iter().any(|&(n, ..)| n == name) || self.syms.class(c).members.contains_key(&name) {
                    continue;
                }
                if extends(self, earlier, b) || direct.iter().any(|&p| extends(self, p, earlier) && extends(self, p, b)) {
                    continue;
                }
                let winner = self.syms.class(earlier).members[&name];
                let marked = self.is_marked_override(winner);
                let of_any = matches!(name, names::TO_STRING | names::HASH_CODE | names::EQUALS);
                let shared = of_any
                    || self.syms.class(earlier).base_types.iter().skip(1).any(|&(x, _)| {
                        extends(self, b, x) && self.syms.class(x).members.contains_key(&name)
                    });
                if !(marked && shared) {
                    conflicts.push((name, earlier, b, marked));
                }
            }
        }
        for like in joined {
            self.add_joined_entry(c, like);
        }
        conflicts
    }

    /// The pairs of methods, and of givens that may be deferred ones, that
    /// `check_conflicting_members` left open: a conflict if a concrete one of `first` takes the
    /// parameters of a concrete one of `second`. A class's conflicts are reported in the order
    /// dotty's `OverridingPairs.Cursor` meets its pairs (`RefChecks.checkAllOverrides`), whatever
    /// order the list has them in: the concrete overriding members before the deferred ones; an
    /// overriding member by its owner's place in the class's linearisation, then by its own place
    /// among its owner's declarations; the overridden one the same way after it. The overriding
    /// side is `first`, the base the linearisation meets first, and a name's place is that of
    /// its alternative that conflicts.
    pub(super) fn check_inherited_conflicts(&mut self) {
        type Place = (u32, FileId, u32, u32);
        type Pair = (bool, usize, usize, usize, usize);
        let mut conflicts: Vec<(Place, Pair, (ClassId, Name, ClassId, ClassId, bool))> = Vec::new();
        for (c, name, first, second, marked) in std::mem::take(&mut self.inherited_pairs) {
            if self.record_synthesizes(c, name) {
                continue;
            }
            let bases: Vec<(ClassId, TypeId)> = self.syms.class(c).base_types.clone();
            let Some(&(_, second_ty)) = bases.iter().find(|&&(b, _)| b == second) else { continue };
            let rank = |b: ClassId| bases.iter().position(|&(x, _)| x == b).unwrap_or(usize::MAX);
            let declared = |t: &Self, owner: ClassId, m: SymId| t.syms.class(owner).member_order.iter().position(|&x| x == m).unwrap_or(usize::MAX);
            let mut conflict: Option<Pair> = None;
            let mut i = 0;
            while let Some(a) = self.own_alternative(first, name, i) {
                i += 1;
                let mut j = 0;
                while let Some(b) = self.own_alternative(second, name, j) {
                    j += 1;
                    let deferred = self.is_deferred_given(a) || self.is_abstract_member(a);
                    if !deferred
                        && !self.is_deferred_given(b)
                        && !self.is_abstract_member(b)
                        && self.inherited_members_match(c, &bases, a, b, second_ty)
                    {
                        let pair = (deferred, rank(first), declared(self, first, a), rank(second), declared(self, second, b));
                        conflict = Some(conflict.map_or(pair, |least| least.min(pair)));
                    }
                }
            }
            if let Some(pair) = conflict {
                let info = self.syms.class(c);
                let place = (self.syms.file_rank(info.file), info.file, info.span.start, info.span.end);
                conflicts.push((place, pair, (c, name, first, second, marked)));
            }
        }
        conflicts.sort_by(|x, y| (x.0, x.1).cmp(&(y.0, y.1)).then_with(|| self.name_ref(x.2 .1).cmp(self.name_ref(y.2 .1))));
        for (_, _, (c, name, first, second, marked)) in conflicts {
            self.report_conflicting_members(c, name, first, second, marked);
        }
    }

    /// Whether the method `p` declares type or value parameters, as its definition is written or
    /// its jar's signature has them: a value of its name is then another member beside it.
    fn declares_parameters(&mut self, p: SymId) -> bool {
        let (def, file) = (self.syms.sym(p).def, self.syms.sym(p).file);
        if let (Some(d), false) = (def, self.in_jar(file)) {
            if let ast::DefKind::Fun(f) = &self.ast(file).def(d).kind {
                return !f.tparams.is_empty() || f.clauses.iter().any(|cl| !cl.params.is_empty());
            }
        }
        let sig = self.sig_arc(p);
        !sig.tparams.is_empty() || sig.clauses.iter().any(|cl| !cl.params.is_empty())
    }

    /// Whether two concrete members of one name that `c` inherits from unrelated ancestors are one
    /// member twice, dotty's `Denotation.matches`: their target names are one, and two values match,
    /// a value matches a method of no type or value parameters (`MethodNotAMethodMatch`), and two
    /// methods match where they take the same parameters. A value and a method that takes parameters
    /// are two members of the name.
    pub(super) fn inherited_members_match(&mut self, c: ClassId, bases: &[(ClassId, TypeId)], a: SymId, b: SymId, b_ty: TypeId) -> bool {
        let value = |t: &Self, s: SymId| matches!(t.syms.sym(s).kind, SymKind::Val | SymKind::Var);
        let (va, vb) = (value(self, a), value(self, b));
        if (va || vb) && !self.same_target_name(a, b) {
            return false;
        }
        match (va, vb) {
            (true, true) => true,
            (true, false) | (false, true) => {
                let method = if va { b } else { a };
                let sig = self.sig_arc(method);
                sig.tparams.is_empty() && sig.clauses.iter().all(|cl| cl.params.is_empty())
            }
            (false, false) => self.same_parameters(c, bases, a, b, b_ty),
        }
    }

    fn report_conflicting_members(&mut self, c: ClassId, name: Name, first: ClassId, second: ClassId, marked: bool) {
        let (span, file) = (self.syms.class(c).span, self.syms.class(c).file);
        let msg = if marked {
            format!(
                "{} in {} cannot override the concrete {} in {} without a member that both override",
                self.name_str(name),
                self.class_description(first),
                self.name_str(name),
                self.class_description(second)
            )
        } else {
            format!(
                "{} inherits conflicting members: {} in {} and {} in {}; declare an override in {}",
                self.class_description(c),
                self.name_str(name),
                self.class_description(second),
                self.name_str(name),
                self.class_description(first),
                self.class_description(c)
            )
        };
        self.diags.error_by(crate::source::Group::RefChecks, file, span, msg);
    }

    pub(super) fn class_description(&self, c: ClassId) -> String {
        let info = self.syms.class(c);
        let kind = match info.kind {
            ClassKind::Trait => "trait",
            ClassKind::Object => "object",
            ClassKind::Enum => "enum",
            ClassKind::EnumCase => "case",
            ClassKind::Anon => "anonymous class",
            _ => "class",
        };
        // `AnyRef` is dotty's alias of the class `Object`, which a message names.
        let name = if c == self.b.any_ref { "Object".to_string() } else { self.name_str(info.name) };
        format!("{} {}", kind, name)
    }

    /// dotty's `showLocated` of a method or a constructor (`PlainPrinter.locatedText`, RefinedPrinter's `kindString`
    /// and `toText`): its kind and name (`method m`, `given instance g`, `constructor C`), then `locationText`.
    pub(super) fn located_text(&self, sym: SymId, ctor: Option<ClassId>) -> String {
        if let Some(c) = ctor {
            return format!("constructor {}{}", self.name_str(self.syms.class(c).name), self.location_text(Owner::Class(c)));
        }
        let info = self.syms.sym(sym);
        if let Owner::Class(c) = info.owner {
            if info.name == crate::names::INIT {
                return format!("constructor {}{}", self.name_str(self.syms.class(c).name), self.location_text(Owner::Class(c)));
            }
        }
        let kind = if info.kind == SymKind::Given || info.mods & mods::GIVEN != 0 { "given instance" } else { "method" };
        format!("{} {}{}", kind, self.name_str(info.name), self.location_text(info.owner))
    }

    /// dotty's `showLocated` of a member the typer selected that a creation implements (`Typer.issueErrors`'
    /// `methPart(fun)`): a case class's or an enum case's companion `apply`, a case class's `copy`.
    pub(super) fn located_member(&self, member: &str, c: ClassId, of_companion: bool) -> String {
        let at = if of_companion {
            // an enum case's companion holds no class of teq's: the object is named as the case
            let k = self.syms.class(c).companion.unwrap_or(c);
            format!(" in object {}", self.name_str(self.syms.class(k).name))
        } else {
            format!(" in class {}", self.name_str(self.syms.class(c).name))
        };
        format!("method {}{}", member, at)
    }

    /// dotty's `PlainPrinter.locationText`: ` in <owner>` where the effective owner (`skipWeakOwner`: a package
    /// object's member is its package's) is a class that is no empty prefix (`isEmptyPrefix`: the root, the empty
    /// package, an anonymous class), else nothing; a package (dotty's package class) is `package a.b`.
    pub(super) fn location_text(&self, owner: Owner) -> String {
        let mut owner = owner;
        while let Owner::Class(c) = owner {
            if !self.is_package_object(c) {
                break;
            }
            owner = self.syms.class(c).owner;
        }
        match owner {
            Owner::Class(c) if self.syms.class(c).kind != ClassKind::Anon => {
                let info = self.syms.class(c);
                let kind = match info.kind {
                    ClassKind::Trait => "trait",
                    ClassKind::Object | ClassKind::GivenImpl => "object",
                    _ => "class",
                };
                let name = if c == self.b.any_ref { "Object".to_string() } else { self.name_str(info.name) };
                format!(" in {} {}", kind, name)
            }
            Owner::Package(p) => {
                let mut parts = Vec::new();
                let mut at = Some(p);
                while let Some(q) = at {
                    let info = self.syms.pkg(q);
                    if q == crate::symbols::ROOT_PKG || info.name == crate::names::EMPTY {
                        break;
                    }
                    parts.push(self.name_str(info.name));
                    at = info.parent;
                }
                if parts.is_empty() {
                    return String::new();
                }
                parts.reverse();
                format!(" in package {}", parts.join("."))
            }
            _ => String::new(),
        }
    }
}

enum Bound {
    Frame(usize),
    Pkg(PkgId),
    Import(ResolvedImport),
}

/// A type argument to check against its parameter's bounds once every class is complete.
pub struct DeferredBound {
    arg: TypeId,
    /// A wildcard argument's two ends as written: its bounds are checked by them (`checkOverlapsBounds`), the lower
    /// end against the upper bound and the upper end against the lower bound.
    ends: Option<(TypeId, TypeId)>,
    /// The application's arguments where it is a class's with a wildcard argument: an F-bounded one among them meets
    /// the bound through its narrowed bound (`boundsViolations`' `narrowBound`), read when the check runs.
    narrow: Vec<TypeId>,
    /// The GADT constraints in force where the application was written (a case's body), each parameter as its type:
    /// the check runs under them (`PostTyper` restores a `CaseDef`'s `InferredGadtConstraints`).
    gadt: Vec<(TypeId, TypeId, i8)>,
    upper: Option<TypeId>,
    lower: Option<TypeId>,
    /// A higher-kinded argument's parameter, whose upper bound the check reads when it runs,
    /// with the application's parameters and arguments, which the bound is read through: each
    /// parameter as its type.
    of: Option<(TypeId, Vec<(TypeId, TypeId)>)>,
    span: Span,
    file: FileId,
    transparent: Vec<ClassId>,
    /// Whether the type application stands in a body (`Diagnostics::of_bodies` when it was
    /// resolved), as what the check reports then does.
    of_body: bool,
    /// The completion that resolved the type application (`Diagnostics::owner`), which owns what
    /// the check reports and decides whether it stands where a unit suspends at typing
    /// (`Worker::keep_typing_reports`).
    pub(super) owner: crate::source::DiagOwner,
    /// As `DeferredMatch::definition`.
    pub(super) definition: Option<SymId>,
}

impl DeferredBound {
    /// Where the bound was deferred, for the merge's order.
    pub fn site(&self) -> (FileId, u32, u32) {
        (self.file, self.span.start, self.span.end)
    }
}

impl DeferredBound {
    /// The types it holds, for the measurement of what outlives the body phase.
    pub(super) fn types(&self) -> impl Iterator<Item = TypeId> + '_ {
        let of = self.of.iter().flat_map(|(p, applied)| std::iter::once(*p).chain(applied.iter().flat_map(|&(q, t)| [q, t])));
        std::iter::once(self.arg).chain(self.ends.iter().flat_map(|&(l, h)| [l, h])).chain(self.narrow.iter().copied()).chain(self.gadt.iter().flat_map(|&(p, t, _)| [p, t])).chain(self.upper).chain(self.lower).chain(of)
    }

    pub(super) fn remap(&mut self, class: impl Fn(ClassId) -> ClassId, ty: impl Fn(TypeId) -> TypeId) {
        for c in &mut self.transparent {
            *c = class(*c);
        }
        self.arg = ty(self.arg);
        self.ends = self.ends.map(|(l, h)| (ty(l), ty(h)));
        for x in &mut self.narrow {
            *x = ty(*x);
        }
        for (p, t, _) in &mut self.gadt {
            (*p, *t) = (ty(*p), ty(*t));
        }
        self.upper = self.upper.map(&ty);
        self.lower = self.lower.map(&ty);
        if let Some((p, applied)) = &mut self.of {
            *p = ty(*p);
            for (q, t) in applied {
                (*q, *t) = (ty(*q), ty(*t));
            }
        }
    }
}

/// What `Worker::lookup` finds at each stage of the binding precedence.
trait Binding: Copy {
    fn in_frame(t: &mut Worker, frame: usize, innermost_class: bool, name: Name) -> Option<Self>;
    fn via_import(t: &mut Worker, imp: ResolvedImport, name: Name) -> Option<Self>;
    /// Whether the binding is a term's, which an imported extension method can make ambiguous.
    const IS_TERM: bool = false;
    fn in_pkg(t: &mut Worker, p: PkgId, name: Name) -> Option<Self>;
    /// A top-level package, visible from every file; the other members of the empty package are
    /// only visible to files without a package clause, through `in_pkg`.
    fn root_package(t: &mut Worker, name: Name) -> Option<Self>;
    fn same(t: &mut Worker, a: Self, b: Self) -> bool;
    /// The file of a definition, for the same-compilation-unit rule of package members.
    fn file(t: &Worker, r: Self) -> Option<FileId>;
    /// Whether a binding found in the class frame `frame` is a member the class inherits.
    fn inherited(_t: &Worker, _r: Self, _frame: usize) -> bool {
        false
    }
    /// The package the binding names, if it names one.
    fn package(_r: Self) -> Option<PkgId> {
        None
    }
}

impl Binding for TermRef {
    const IS_TERM: bool = true;

    fn package(r: TermRef) -> Option<PkgId> {
        match r {
            TermRef::Package(p) => Some(p),
            _ => None,
        }
    }

    #[inline(always)]
    fn in_frame(t: &mut Worker, frame: usize, innermost_class: bool, name: Name) -> Option<TermRef> {
        match &t.env.frames[frame] {
            Frame::Locals { names, classes, .. } => names
                .iter()
                .rev()
                .find(|(n, _)| *n == name)
                .map(|&(_, s)| match t.syms.sym(s).kind {
                    SymKind::Object(_) => TermRef::Global(s),
                    _ => TermRef::Local(s),
                })
                .or_else(|| classes.iter().rev().find(|(n, _)| *n == name).map(|&(_, c)| c).filter(|&c| !t.skip_proxy(c)).map(TermRef::Class)),
            // A class's constructor frame names nothing: a parent's argument is typed outside the class.
            Frame::Ctor(_) => None,
            Frame::Class(c) => {
                let c = *c;
                if t.syms.class(c).self_alias == name {
                    return Some(TermRef::SelfAlias(c));
                }
                let kind = t.syms.class(c).kind;
                if kind == ClassKind::Object {
                    let found = t.module_term(c, name).or_else(|| t.inherited_protected(c, name).map(|s| TermRef::ModuleMember(c, s)));
                    return found.map(|r| match r {
                        TermRef::ModuleMember(m, s) if m == c && innermost_class => TermRef::This(c, s),
                        other => other,
                    });
                }
                if t.parent_args_of == Some(c) || t.sam_classes.contains_key(&c) {
                    return None;
                }
                t.complete_class(c);
                let self_ty = t.syms.this_type(c);
                let bare = std::mem::replace(&mut t.bare_lookup, true);
                let member = t.find_member(self_ty, name);
                t.bare_lookup = bare;
                if let Some((s, _)) = member {
                    return Some(TermRef::This(c, s));
                }
                if let Some(n) = t.syms.class(c).nested.get(&name).copied().or_else(|| t.inherited_nested_class(c, name)) {
                    if !t.skip_proxy(n) {
                        return Some(TermRef::Class(n));
                    }
                }
                if let Some(k) = t.class_exported_alias_term(c, name).or_else(|| t.self_type_exported_alias_term(c, name)) {
                    return Some(TermRef::Class(k));
                }
                if kind == ClassKind::Enum {
                    let companion = t.syms.class(c).companion;
                    if let Some(r) = companion.and_then(|co| t.module_term(co, name)) {
                        return Some(r);
                    }
                }
                if let Some(r) = t.exports_of(c).as_ref().and_then(|e| e.terms.get(&name)).copied() {
                    t.ref_exported = true;
                    return Some(r);
                }
                // What a class of the self type exports is a member of the self type, found
                // through `this` (lila's `FlashHelper`, `self: I18nHelper =>`, reading the `trans`
                // that `I18nHelper` exports).
                if let Some(r) = t.self_type_export(c, |e| e.terms.get(&name).copied()) {
                    return Some(r);
                }
                if t.extension_call_head {
                    return t.class_extension_term(c, name);
                }
                None
            }
        }
    }

    #[inline]
    fn via_import(t: &mut Worker, imp: ResolvedImport, name: Name) -> Option<TermRef> {
        match imp.target {
            ImportTarget::PkgMember(p, orig) if imp.name == Some(name) => t.pkg_term(p, orig),
            // A wildcard brings no member the site cannot access (`ImportInfo`'s `isAccessible`).
            ImportTarget::PkgAll(p) if imp.name.is_none() => t.pkg_term(p, name).filter(|&r| !t.is_given_ref(r) && t.package_member_denied(p, r).is_none()),
            ImportTarget::PkgGivens(p) => t.pkg_term(p, name).filter(|&r| t.is_given_ref(r) && t.import_admits_ref(imp, r)),
            ImportTarget::ClassMember(c, orig) if imp.name == Some(name) => t.module_term(c, orig),
            ImportTarget::ClassAll(c) if imp.name.is_none() => {
                t.module_term(c, name).filter(|&r| !t.is_given_ref(r) && t.wildcard_term_accessible(r))
            }
            ImportTarget::ClassGivens(c) => t.module_term(c, name).filter(|&r| t.is_given_ref(r) && t.import_admits_ref(imp, r)),
            ImportTarget::ValueGivens(_) => t.value_import_term(imp, name).filter(|&r| t.import_admits_ref(imp, r)),
            ImportTarget::ValueMember(..) | ImportTarget::ValueAll(_) => t.value_import_term(imp, name),
            _ => None,
        }
    }

    #[inline]
    fn in_pkg(t: &mut Worker, p: PkgId, name: Name) -> Option<TermRef> {
        t.pkg_term(p, name)
    }

    fn root_package(t: &mut Worker, name: Name) -> Option<TermRef> {
        t.demand_pkg(ROOT_PKG, name).map(TermRef::Package)
    }

    /// dotty's `isSameRef`: a stable forwarder of an object or of a top-level definition is that
    /// definition's path, a subtype of it and it of the forwarder (`trans` imported by name and
    /// through a value whose class exports it), another module's forwarder read from its pickle
    /// too (`zio.ZIO` beside a prelude's `export zio.ZIO`), and a val declared as an object's
    /// singleton (`val T: p.T.type = p.T`) that object.
    fn same(t: &mut Worker, a: TermRef, b: TermRef) -> bool {
        if super::exports::same_term(a, b) || matches!((names_object(t, a), names_object(t, b)), (Some(x), Some(y)) if x == y) {
            return true;
        }
        let forwarder = |t: &Worker, r: TermRef| r.sym().is_some_and(|s| t.syms.sym(s).stable && (t.syms.is_forwarder(s) || t.is_pickled_forwarder(s)));
        (forwarder(t, a) || forwarder(t, b)) && matches!((t.forwarded_term_target(a), t.forwarded_term_target(b)), (Some(x), Some(y)) if x == y)
    }

    fn file(t: &Worker, r: TermRef) -> Option<FileId> {
        match r {
            TermRef::Class(c) => Some(t.syms.class(c).file),
            TermRef::Package(_) => None,
            other => other.sym().map(|s| t.syms.sym(s).file),
        }
    }

    #[inline]
    fn inherited(t: &Worker, r: TermRef, frame: usize) -> bool {
        let (TermRef::This(k, s) | TermRef::ModuleMember(k, s)) = r else { return false };
        let info = t.syms.sym(s);
        // A val declared with a singleton type is the path it names, which scalac takes for a
        // compatible path rather than another binding.
        let names_a_path = info.def.map_or(false, |d| {
            matches!(&t.ast(info.file).def(d).kind, ast::DefKind::Val { ty: Some(ty), .. } if matches!(t.ast(info.file).ty(*ty), TyExpr::Singleton(_)))
        });
        matches!(t.env.frames.get(frame), Some(Frame::Class(f)) if *f == k)
            && info.owner != Owner::Class(k)
            && !matches!(info.kind, SymKind::Param)
            && !names_a_path
    }
}

/// The object a term binding names: the object itself, or a val whose type is the object's, as
/// `isSameRef` compares the two refs by their types: the val's signature is completed here, a
/// declared `Target.type` or an alias of it alike, and one in the middle of its completion on
/// this worker names none (a cycle, which one worker's walk meets alike); one another worker of a
/// fork is completing is waited for (`sig_of`), as one worker's walk reads it complete.
fn names_object(t: &mut Worker, r: TermRef) -> Option<ClassId> {
    let s = r.sym()?;
    match t.syms.sym(s).kind {
        SymKind::Object(c) => Some(c),
        SymKind::Val if !(t.syms.sym_cells.get(s.0) == crate::symbols::Completion::InProgress && (!t.forked || t.syms.sym_cells.mine(s.0))) => {
            let ret = t.sig_of(s).ret;
            let ret = t.deref_alias(ret);
            match t.types.get(ret) {
                Type::Class(c, _) if t.syms.class(c).kind == ClassKind::Object => Some(c),
                _ => None,
            }
        }
        _ => None,
    }
}

impl Binding for TypeRef {
    #[inline]
    fn in_frame(t: &mut Worker, frame: usize, _: bool, name: Name) -> Option<TypeRef> {
        match &t.env.frames[frame] {
            Frame::Locals { tparams, classes, aliases, .. } => classes
                .iter()
                .rev()
                .find(|(n, _)| *n == name)
                .map(|&(_, c)| TypeRef::Class(c))
                .or_else(|| aliases.iter().rev().find(|(n, _)| *n == name).map(|&(_, a)| TypeRef::Alias(a)))
                .or_else(|| tparams.iter().rev().find(|(n, _)| *n == name).map(|&(_, p)| TypeRef::Param(p))),
            // A class's constructor frame names no type.
            Frame::Ctor(_) => None,
            Frame::Class(c) => {
                let c = *c;
                t.class_scope_type(c, name)
            }
        }
    }

    #[inline]
    fn via_import(t: &mut Worker, imp: ResolvedImport, name: Name) -> Option<TypeRef> {
        match imp.target {
            ImportTarget::PkgMember(p, orig) if imp.name == Some(name) => t.pkg_type(p, orig),
            ImportTarget::PkgAll(p) if imp.name.is_none() => t.pkg_type(p, name),
            ImportTarget::ClassMember(c, orig) if imp.name == Some(name) => t.module_type(c, orig),
            ImportTarget::ClassAll(c) if imp.name.is_none() => t.module_type(c, name).filter(|&r| t.wildcard_type_accessible(r)),
            ImportTarget::ValueMember(..) | ImportTarget::ValueAll(_) => t.value_import_type(imp, name),
            _ => None,
        }
    }

    #[inline]
    fn in_pkg(t: &mut Worker, p: PkgId, name: Name) -> Option<TypeRef> {
        t.pkg_type(p, name)
    }

    fn root_package(_: &mut Worker, _: Name) -> Option<TypeRef> {
        None
    }

    /// dotty's `isSameRef`, the two references each other's subtypes: one type under two names,
    /// an export's type forwarder and what it names among them, is one binding.
    fn same(t: &mut Worker, a: TypeRef, b: TypeRef) -> bool {
        a == b || matches!((t.forwarded_type_target(a), t.forwarded_type_target(b)), (Some(x), Some(y)) if x == y)
    }

    fn file(t: &Worker, r: TypeRef) -> Option<FileId> {
        match r {
            TypeRef::Class(c) => Some(t.syms.class(c).file),
            TypeRef::Alias(a) => Some(t.syms.aliases[a.idx()].file),
            TypeRef::Member(c, _) => Some(t.syms.class(c).file),
            TypeRef::ValueMember(v, _) => Some(t.syms.sym(t.import_values[v.0 as usize].0).file),
            TypeRef::Param(_) => None,
        }
    }
}

/// A type's binding with the package the name reaches it through: a package of the file's chain or one an import
/// selects from; none for a definition in scope, an object's member (`Predef`'s) or a value's. The infix check reads
/// the owner of what it reaches by it (`Checking.checkValidInfix`'s `meth.maybeOwner`).
#[derive(Clone, Copy)]
pub(super) struct TypeReach {
    pub r: TypeRef,
    pub pkg: Option<PkgId>,
}

impl Binding for TypeReach {
    fn in_frame(t: &mut Worker, frame: usize, innermost_class: bool, name: Name) -> Option<TypeReach> {
        <TypeRef as Binding>::in_frame(t, frame, innermost_class, name).map(|r| TypeReach { r, pkg: None })
    }

    fn via_import(t: &mut Worker, imp: ResolvedImport, name: Name) -> Option<TypeReach> {
        let pkg = match imp.target {
            ImportTarget::PkgMember(p, _) | ImportTarget::PkgAll(p) => Some(p),
            _ => None,
        };
        <TypeRef as Binding>::via_import(t, imp, name).map(|r| TypeReach { r, pkg })
    }

    fn in_pkg(t: &mut Worker, p: PkgId, name: Name) -> Option<TypeReach> {
        t.pkg_type(p, name).map(|r| TypeReach { r, pkg: Some(p) })
    }

    fn root_package(_: &mut Worker, _: Name) -> Option<TypeReach> {
        None
    }

    fn same(t: &mut Worker, a: TypeReach, b: TypeReach) -> bool {
        <TypeRef as Binding>::same(t, a.r, b.r)
    }

    fn file(t: &Worker, r: TypeReach) -> Option<FileId> {
        <TypeRef as Binding>::file(t, r.r)
    }
}

/// Whether `ty` names a member or the singleton of a path rooted at a name `is_param` takes
/// (`p.MirroredElemTypes`, `p.type`): a parameter's, where it takes a method's parameters.
pub(super) fn ty_selects_from(ast: &ast::Ast, ty: TyExprId, is_param: &dyn Fn(Name) -> bool) -> bool {
    fn root(ast: &ast::Ast, ty: TyExprId) -> Option<Name> {
        match ast.ty(ty) {
            TyExpr::Name(n) => Some(n),
            TyExpr::Select(q, _) => root(ast, q),
            _ => None,
        }
    }
    let any = |l: ast::ListRef| ast.ty_list(l).iter().any(|&t| ty_selects_from(ast, t, is_param));
    match ast.ty(ty) {
        TyExpr::Select(q, _) | TyExpr::Singleton(q) => root(ast, q).is_some_and(is_param),
        TyExpr::Apply(f, args) => ty_selects_from(ast, f, is_param) || any(args),
        TyExpr::Fun(params, ret) | TyExpr::CtxFun(params, ret) => any(params) || ty_selects_from(ast, ret, is_param),
        TyExpr::Tuple(items) | TyExpr::NamedTuple(_, items) => any(items),
        TyExpr::Union(a, b) | TyExpr::Inter(a, b) | TyExpr::BoundedWildcard(a, b) => ty_selects_from(ast, a, is_param) || ty_selects_from(ast, b, is_param),
        TyExpr::ByName(t) | TyExpr::Repeated(t) | TyExpr::Unchecked(t) | TyExpr::UncheckedVariance(t) | TyExpr::Annotated(t, _) | TyExpr::Lambda(_, t) | TyExpr::PolyFun(_, t) => {
            ty_selects_from(ast, t, is_param)
        }
        TyExpr::Project(t, _) | TyExpr::Refined(t, _) => ty_selects_from(ast, t, is_param),
        _ => false,
    }
}

/// `DesugarEnums.typeParamIsReferenced` (DesugarEnums.scala 201-244) over an enum case's written types: the first
/// reference to one of `names`, the enum's type parameters, in the types of the case's parameters (`valDefHasRef`)
/// or then in its parents' types (`parentHasRef`, the type a parent applies: no argument), with its place; its own
/// type parameters hide a name (`searchRef.apply`'s `underBinders(caseTypeParams, ..)`).
pub(super) fn enum_tparam_reference(ast: &ast::Ast, case: &ast::ClassDef, names: &[Name]) -> Option<(Name, Span)> {
    let mut search = SearchRef { ast, names: names.to_vec() };
    search.under(case.tparams.iter().map(|tp| tp.name).collect(), |s| {
        let params = case.clauses.iter().flat_map(|cl| cl.params.iter());
        params.map(|p| p.ty).chain(case.parents.iter().map(|p| p.ty)).find_map(|t| s.ty(t))
    })
}

/// `typeParamIsReferenced`'s `searchRef`, an `UntypedTreeAccumulator` that stops at the first match: an identifier
/// of a name still searched matches; a type lambda's parameters and a refinement's type members hide their names below
/// them (`underBinders`, by namespace: a term member's name is no type parameter's); every other tree is searched
/// through (`foldOver`). A term path (`x.type`, the qualifier of `x.T`) names no type parameter.
struct SearchRef<'x> {
    ast: &'x ast::Ast,
    names: Vec<Name>,
}

impl SearchRef<'_> {
    fn under<R>(&mut self, binders: Vec<Name>, op: impl FnOnce(&mut Self) -> R) -> R {
        let saved = self.names.clone();
        self.names.retain(|n| !binders.contains(n));
        let r = op(self);
        self.names = saved;
        r
    }

    fn tys(&mut self, l: ast::ListRef) -> Option<(Name, Span)> {
        self.ast.ty_list(l).iter().find_map(|&t| self.ty(t))
    }

    fn opt(&mut self, t: Option<TyExprId>) -> Option<(Name, Span)> {
        t.and_then(|t| self.ty(t))
    }

    fn ty(&mut self, t: TyExprId) -> Option<(Name, Span)> {
        let ast = self.ast;
        match ast.ty(t) {
            TyExpr::Name(n) | TyExpr::TypeVar(n) => self.names.contains(&n).then(|| (n, ast.ty_spans[t.idx()])),
            // An infix type (`A F B`, dotty's `InfixOp`, which the parser applies as `F[A, B]`, its operator after its left
            // operand) folds its left operand, its operator, then its right operand (`foldMoreCases`); an applied
            // type its constructor first.
            TyExpr::Apply(f, args) => match *ast.ty_list(args) {
                [l, r] if ast.ty_spans[f.idx()].start > ast.ty_spans[l.idx()].start => self.ty(l).or_else(|| self.ty(f)).or_else(|| self.ty(r)),
                _ => self.ty(f).or_else(|| self.tys(args)),
            },
            TyExpr::Fun(params, ret) | TyExpr::CtxFun(params, ret) => self.tys(params).or_else(|| self.ty(ret)),
            TyExpr::Tuple(items) | TyExpr::NamedTuple(_, items) => self.tys(items),
            TyExpr::Union(a, b) | TyExpr::Inter(a, b) | TyExpr::BoundedWildcard(a, b) | TyExpr::MatchCase(a, b) => {
                self.ty(a).or_else(|| self.ty(b))
            }
            TyExpr::ByName(u) | TyExpr::Repeated(u) | TyExpr::Unchecked(u) | TyExpr::UncheckedVariance(u) | TyExpr::Project(u, _) => self.ty(u),
            TyExpr::Annotated(u, class) => self.ty(u).or_else(|| self.opt(class)),
            TyExpr::Match(scrutinee, cases) => self.ty(scrutinee).or_else(|| self.tys(cases)),
            // `LambdaTypeTree`: its parameters, their bounds and its body under them.
            TyExpr::Lambda(params, body) => {
                let binders = ast.name_lists[params.range()].to_vec();
                self.under(binders, |s| s.lambda_bounds(t).or_else(|| s.ty(body)))
            }
            // `PolyFunction`, no binder of `searchRef`'s: its parameters' bounds and its function type.
            TyExpr::PolyFun(_, body) => self.lambda_bounds(t).or_else(|| self.ty(body)),
            // `RefinedTypeTree`: the parent and the members, under the members' names. `underBinders` subtracts dotty's
            // `Name`s, a type parameter's a `TypeName`: a type member's name hides it, a val's or a def's, a `TermName`,
            // does not.
            TyExpr::Refined(parent, members) => {
                let defs = ast.def_list(members).to_vec();
                let binders = defs.iter().filter(|&&d| matches!(ast.def(d).kind, DefKind::TypeAlias { .. } | DefKind::Class(_))).map(|&d| ast.def(d).name).collect();
                self.under(binders, |s| s.ty(parent).or_else(|| defs.iter().find_map(|&d| s.member(d))))
            }
            TyExpr::Select(..) | TyExpr::Singleton(_) | TyExpr::Wildcard | TyExpr::Lit(_) | TyExpr::Resolved(_) | TyExpr::MainParam(..) | TyExpr::Error => None,
        }
    }

    /// The bounds of a type lambda's or polymorphic function type's parameters (`Ast::lambda_bounds`).
    fn lambda_bounds(&mut self, t: TyExprId) -> Option<(Name, Span)> {
        let ast = self.ast;
        let bounds = ast.lambda_bounds.iter().find(|(l, _)| *l == t).map_or(&[][..], |&(_, bl)| ast.ty_list(bl));
        bounds.iter().filter(|&&b| b != ast::NO_BOUND).find_map(|&b| self.ty(b))
    }

    fn tparams(&mut self, tps: &[ast::TypeParam]) -> Option<(Name, Span)> {
        tps.iter().find_map(|tp| self.opt(tp.lower).or_else(|| self.opt(tp.upper)).or_else(|| tp.context_bounds.iter().find_map(|&b| self.ty(b))))
    }

    /// A refinement's member as `foldOver` reads its `ValDef`, `DefDef` or `TypeDef`: a method's own type parameters
    /// are no binders of `searchRef`'s, a type member's are its right side's lambda's.
    fn member(&mut self, d: ast::DefId) -> Option<(Name, Span)> {
        let ast = self.ast;
        match &ast.def(d).kind {
            DefKind::Val { ty, .. } => self.opt(*ty),
            DefKind::Fun(f) => self.tparams(&f.tparams).or_else(|| f.clauses.iter().flat_map(|cl| cl.params.iter()).find_map(|p| self.ty(p.ty))).or_else(|| self.opt(f.ret)),
            DefKind::TypeAlias { tparams, rhs, lower, upper } => {
                let binders = tparams.iter().map(|tp| tp.name).collect();
                self.under(binders, |s| s.tparams(tparams).or_else(|| s.opt(*rhs)).or_else(|| s.opt(*lower)).or_else(|| s.opt(*upper)))
            }
            _ => None,
        }
    }
}

/// `TEQ_ALIAS_ORDER=<member>`, a test's switch (`tests/workers/alias_in_progress`): orders the
/// workers on the abstract type member of that name. The first worker to ask for it completes
/// it and holds it in progress until another worker has met it so; every other worker asking
/// while it is unstarted waits until it is claimed. Read once per process, and only where the
/// member is not done.
struct AliasOrder {
    name: String,
    first: std::sync::atomic::AtomicBool,
    met: std::sync::atomic::AtomicBool,
}

fn alias_order() -> Option<&'static AliasOrder> {
    static ORDER: std::sync::OnceLock<Option<AliasOrder>> = std::sync::OnceLock::new();
    ORDER
        .get_or_init(|| {
            let name = std::env::var("TEQ_ALIAS_ORDER").ok().filter(|n| !n.is_empty())?;
            Some(AliasOrder { name, first: false.into(), met: false.into() })
        })
        .as_ref()
}

/// A wait of `TEQ_ALIAS_ORDER`'s until `done`, bounded at 2 s.
fn ordered_wait(done: impl Fn() -> bool) {
    for _ in 0..2000 {
        if done() {
            return;
        }
        std::thread::sleep(std::time::Duration::from_millis(1));
    }
}

/// Whether `b` is a kind and no more: a type lambda with `Any` as its result whose parameters
/// have no lower bound and upper bounds that are kinds alone, as the parser writes `F[G[_]]`'s.
fn kind_only(ast: &crate::ast::Ast, b: TyExprId) -> bool {
    let TyExpr::Lambda(_, body) = ast.ty(b) else { return false };
    if !matches!(ast.ty(body), TyExpr::Resolved(t) if t == ANY) {
        return false;
    }
    match ast.lambda_bounds.iter().find(|(l, _)| *l == b) {
        Some(&(_, bl)) => ast.ty_lists[bl.range()].chunks(2).all(|pair| match *pair {
            [lower, upper] => lower == crate::ast::NO_BOUND && (upper == crate::ast::NO_BOUND || kind_only(ast, upper)),
            _ => false,
        }),
        None => true,
    }
}

/// The heads of the `*:` chain `id` spells, where its tail is written as a name (`EmptyTuple`).
fn chain_heads(ast: &crate::ast::Ast, id: TyExprId) -> Option<usize> {
    let cons_of = |e: TyExprId| match ast.ty(e) {
        TyExpr::Apply(f, args) if args.len == 2 && matches!(ast.ty(f), TyExpr::Name(names::CONS_TUPLE)) => Some(ast.ty_list(args)[1]),
        _ => None,
    };
    let mut tail = cons_of(id)?;
    let mut heads = 1;
    while let Some(next) = cons_of(tail) {
        tail = next;
        heads += 1;
    }
    matches!(ast.ty(tail), TyExpr::Name(_) | TyExpr::Select(..)).then_some(heads)
}

/// A parent's linearisation for `Worker::linearise`: its class's base types as they stand, or
/// those seen through its type arguments or its prefix.
pub(super) enum ParentBases {
    Of(ClassId),
    Seen(Vec<(ClassId, TypeId)>),
}
