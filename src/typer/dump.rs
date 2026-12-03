//! The typed tree as its consumers receive it: the program's units, every definition of its own files and its quotes
//! (the roots of `Worker::dump_roots`), each node with its kind, its type (`type_of`, or that it has none), its
//! resolved member by its whole owner path, its children and its span, after the typer's run and before the
//! interpreter, the pickles and the back ends read the program. Deterministic: names and positions, never an id. It reads the program and writes nothing of it: every function here takes the worker by `&self`, and
//! a type is printed by the walk that makes no type (`Worker::show_as_held`).
use super::Worker;
use crate::ast::ListRef;
use crate::source::FileId;
use crate::symbols::{Owner, SymKind, ROOT_PKG};
use crate::tir::{DefaultOf, TExpr, TExprId, TInit, TPat, TPatId, TStmt};
use crate::types::{ClassId, SymId, Type, TypeId};
use std::borrow::Cow;
use std::collections::BTreeMap;
use std::io::Write;

/// The dump's options as a command line spells them (a working spelling), read here alone: where the dump goes, and
/// its form.
const TO: &str = "--typed-tree";
const FORM: &str = "--typed-tree-format";
#[cfg(test)]
thread_local! {
    /// A unit test's plant: the dump makes a list between its two reads of the lengths.
    static PLANT_MAKE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// The dump's own failures, each message beginning with `OWN`: its print made a type, a list or a variable, where it
/// reads the program alone (`MADE`); or the program holds an initialiser none of its roots reaches (`LOST`).
pub const OWN: &str = "the typed tree's dump";
pub const MADE: &str = "the typed tree's dump made what it reads";
pub const LOST: &str = "the typed tree's dump printed less than the program holds";
/// The commands whose run reaches the dump (`compile`'s hook), which a refusal of its options names.
const TAKEN_BY: &str = "`teq compiler build`, `teq compiler check` and `teq interp`";

/// The two forms of the dump: the indented tree, or one record a node.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Form {
    Tree,
    Nodes,
}

/// The dump a command line asked for: where it goes (a file, or `-` for stdout) and its form.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Asked {
    pub to: String,
    pub form: Form,
}

/// The dump's options as a command line gives them, before they are read whole (`Given::asked`).
#[derive(Default)]
pub struct Given {
    to: Option<String>,
    form: Option<Form>,
}

impl Given {
    /// The dump's options, their names read in this one place (a working spelling): `--typed-tree=<file|->`, where
    /// the dump goes, and `--typed-tree-format=nodes`, one record a node in the place of the indented tree. Whether
    /// `a` is one of them, taken in; `Err` for one without its value, with another value, or given twice.
    pub fn take(&mut self, a: &str) -> Result<bool, ()> {
        let (name, value) = match a.split_once('=') {
            Some((name, value)) => (name, Some(value)),
            None => (a, None),
        };
        match (name, value) {
            (TO, Some(to)) if !to.is_empty() && self.to.is_none() => self.to = Some(to.to_string()),
            (FORM, Some("nodes")) if self.form.is_none() => self.form = Some(Form::Nodes),
            (TO | FORM, _) => return Err(()),
            _ => return Ok(false),
        }
        Ok(true)
    }

    /// The refusal of the options given (`belongs`), the first of them named; none where none was given.
    pub fn refusal(&self, beside: Option<&str>) -> Option<String> {
        let name = if self.to.is_some() { TO } else if self.form.is_some() { FORM } else { return None };
        Some(belongs(name, beside))
    }

    /// The dump asked for, or none; `Err` for a form without the file.
    pub fn asked(self) -> Result<Option<Asked>, ()> {
        match (self.to, self.form) {
            (Some(to), form) => Ok(Some(Asked { to, form: form.unwrap_or(Form::Tree) })),
            (None, None) => Ok(None),
            (None, Some(_)) => Err(()),
        }
    }
}

impl Asked {
    /// The refusal of the dump asked for, where its command takes it but not beside `beside` (`belongs`).
    pub fn refusal(&self, beside: &str) -> String {
        belongs(TO, Some(beside))
    }
}

/// The refusal of the dump's option `name` as the tree's other refusals of an option name the commands it belongs to
/// (`--index belongs to ...`): "<name> belongs to <TAKEN_BY>", and `beside`, what the command is refused beside.
fn belongs(name: &str, beside: Option<&str>) -> String {
    match beside {
        Some(beside) => format!("{name} belongs to {TAKEN_BY}, {beside}"),
        None => format!("{name} belongs to {TAKEN_BY}"),
    }
}

/// The refusal of `a` by a command that never reaches the dump; none where `a` is no option of the dump, by its name
/// alone (`TO`, `FORM`): a malformed one is refused as a well formed one.
pub fn refusal(a: &str) -> Option<String> {
    let name = a.split_once('=').map_or(a, |(name, _)| name);
    [TO, FORM].into_iter().find(|&n| n == name).map(|n| belongs(n, None))
}

/// For a command that never reaches the dump, before its usage: the refusal of the first of `args` that is an option
/// of the dump (`refusal`), on stderr.
pub fn tell_refusal<'s>(args: impl IntoIterator<Item = &'s str>) {
    if let Some(refusal) = args.into_iter().find_map(refusal) {
        eprintln!("{}", refusal);
    }
}

/// A text of the records form with no tab, line end or backslash of its own: each written `\\`, `\t`, `\n`, `\r`.
fn escaped(text: &str) -> Cow<'_, str> {
    if !text.contains(['\\', '\t', '\n', '\r']) {
        return Cow::Borrowed(text);
    }
    let mut out = String::with_capacity(text.len() + 8);
    for c in text.chars() {
        match c {
            '\\' => out.push_str("\\\\"),
            '\t' => out.push_str("\\t"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            c => out.push(c),
        }
    }
    Cow::Owned(out)
}

/// The inference variables a recorded type holds: none, instantiated ones alone (their instances followed), or one
/// still open.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum Held {
    None,
    Instantiated,
    Open,
}

struct Out {
    text: String,
    /// By kind: the nodes, and those with no type.
    nodes: BTreeMap<&'static str, (u64, u64)>,
    /// By kind: the nodes whose type holds instantiated variables alone, and those whose type holds an open one.
    vars: BTreeMap<&'static str, (u64, u64)>,
    /// One record a node: its number in the definition, its parent's number, the kind, the detail, the type and the
    /// span, tab-separated; else the indented tree.
    records: bool,
    next: u32,
    parent: Vec<u32>,
    /// The nodes printed, which `Worker::val_init`'s initialisers are held to.
    seen: std::collections::HashSet<TExprId>,
}

impl Out {
    /// A line that is no node's record: indented by `depth` in the tree, a comment (`# `) of the records, escaped.
    fn note(&mut self, depth: usize, text: &str) {
        if self.records {
            self.text.push_str("# ");
            self.text.push_str(&escaped(text));
        } else {
            self.text.push_str(&"  ".repeat(depth));
            self.text.push_str(text);
        }
        self.text.push('\n');
    }
}

/// A definition the dump prints, as the program holds it: its unit (its file's place among the program's units, the
/// run's order of them; after them all for a quote, which holds no file), its file and place, its head and its roots,
/// each with its label.
struct Def {
    unit: usize,
    file: Option<FileId>,
    start: u32,
    head: String,
    roots: Vec<(String, Part)>,
}

/// What a root holds: an expression; a list of statements (a parent's prelude); an ancestor trait's call, its prelude
/// and its arguments; or nothing but its label (a method of a class an inline definition holds, printed as the
/// function it is).
#[derive(Clone, Copy)]
enum Part {
    Expr(TExprId),
    Stmts(ListRef),
    Call(ListRef, ListRef),
    Label,
}

impl<'a> Worker<'a> {
    /// The dump `asked` names, written whole to its file or to stdout: the roots of its one list (`dump_roots`), each
    /// unit's line before its definitions. Every run shows that its print adds no type, no list and no variable: the
    /// type store's lengths (types, lists) and the variable table's, read before the dump prints and again after; a
    /// difference is the dump's own failure (its message starts with `MADE`), and nothing is written. An entry changed
    /// in place is not what the two reads observe. And every initialiser `Worker::val_init` holds of the program's
    /// files is a node it printed, or it is its own failure (`LOST`), and nothing is written.
    pub fn write_typed_tree(&self, asked: &Asked) -> std::io::Result<()> {
        let before = (self.types.len(), self.tvars.len());
        let (units, defs) = self.dump_roots();
        let records = asked.form == Form::Nodes;
        let mut out = Out { text: String::new(), nodes: BTreeMap::new(), vars: BTreeMap::new(), records, next: 0, parent: Vec::new(), seen: Default::default() };
        // Each definition printed whole, then all of them in the order of their unit, position and head, and of their
        // text where those are one (a class's synthesized members at its position, of classes of one name): the
        // program's own order of them is the order the workers made them in.
        let mut printed = Vec::with_capacity(defs.len());
        for def in &defs {
            let file = def.file.map_or(String::new(), |f| self.dump_path(f));
            match def.file {
                Some(f) => out.note(0, &format!("{}  @{}", def.head, self.dump_place(f, def.start))),
                None => out.note(0, &def.head),
            }
            out.next = 0;
            for (label, part) in &def.roots {
                if records {
                    out.parent = vec![0];
                }
                out.note(1, label);
                match *part {
                    Part::Expr(e) => self.dump_node(e, 2, &file, &mut out),
                    Part::Stmts(l) => self.dump_stmts(l, 2, &file, &mut out),
                    Part::Call(prelude, args) => {
                        if !prelude.is_empty() {
                            out.note(2, "prelude");
                            self.dump_stmts(prelude, 3, &file, &mut out);
                        }
                        for &a in self.prog.expr_list(args) {
                            self.dump_node(a, 2, &file, &mut out);
                        }
                    }
                    Part::Label => {}
                }
            }
            printed.push((def.unit, def.start, &def.head, std::mem::take(&mut out.text)));
        }
        printed.sort();
        // Each unit's line, then its definitions; the quotes after the units.
        let mut text = String::new();
        let mut at = printed.into_iter().peekable();
        for (u, line) in units.iter().enumerate() {
            out.note(0, line);
            text.push_str(&std::mem::take(&mut out.text));
            while let Some((_, _, _, t)) = at.next_if(|d| d.0 == u) {
                text.push_str(&t);
            }
        }
        text.extend(at.map(|(_, _, _, t)| t));
        out.text = text;
        let total: u64 = out.nodes.values().map(|v| v.0).sum();
        let untyped: u64 = out.nodes.values().map(|v| v.1).sum();
        out.text.push_str(&format!("// nodes {total}; with no type {untyped}"));
        for (k, (n, u)) in &out.nodes {
            out.text.push_str(&format!("; {k} {n}/{u}"));
        }
        // The nodes whose recorded type still holds an inference variable, instantiated ones alone or an open one.
        let instantiated: u64 = out.vars.values().map(|v| v.0).sum();
        let open: u64 = out.vars.values().map(|v| v.1).sum();
        out.text.push_str(&format!("; holding an inference variable, instantiated/open {instantiated}/{open}"));
        if !out.vars.is_empty() {
            let kinds: Vec<String> = out.vars.iter().map(|(k, (i, o))| format!("{k} {i}/{o}")).collect();
            out.text.push_str(&format!(" ({})", kinds.join(", ")));
        }
        out.text.push('\n');
        #[cfg(test)]
        if PLANT_MAKE.with(|p| p.get()) {
            // the plant of `a_type_made_during_the_dump_is_its_failure`: a list no program holds, made mid-dump
            self.types.list(&[crate::types::ANY, crate::types::NOTHING, crate::types::ANY, crate::types::NOTHING, crate::types::ANY, crate::types::ANY, crate::types::NOTHING, crate::types::NOTHING, crate::types::ANY]);
        }
        // Every initialiser `Worker::val_init` holds of the program's files (a top-level val's, a field's, a default
        // getter's) is a node the dump printed under one of its roots: one that no root reaches is a root the list
        // lacks, the dump's own failure, and nothing is written.
        let mut lost: Vec<String> = self.val_init.iter().filter(|&(s, e)| self.is_program_file(self.syms.sym(*s).file) && !out.seen.contains(e)).map(|(&s, _)| self.dump_member(s)).collect();
        if !lost.is_empty() {
            lost.sort();
            return Err(std::io::Error::new(std::io::ErrorKind::InvalidData, format!("{LOST}: `Worker::val_init` holds the initialisers of {}, which none of its roots reaches", lost.join(", "))));
        }
        let after = (self.types.len(), self.tvars.len());
        if after != before {
            let ((t0, l0), v0, (t1, l1), v1) = (before.0, before.1, after.0, after.1);
            return Err(std::io::Error::new(
                std::io::ErrorKind::InvalidData,
                format!("{MADE}: the type store held {t0} types and {l0} lists before it printed and {t1} and {l1} after; the variable table {v0} variables before and {v1} after"),
            ));
        }
        if asked.to == "-" {
            let mut stdout = std::io::stdout().lock();
            stdout.write_all(out.text.as_bytes())?;
            stdout.flush()
        } else {
            std::fs::write(&asked.to, &out.text)
        }
    }

    /// The dump's roots, its one list of them (tests/typed-tree/roots.py holds every field that holds an expression
    /// to it): the program's units, a line each in the run's order of them with the package its clause names
    /// (`Worker::file_pkgs`), and the definitions of their files, each with the expressions it holds, read as held:
    /// - a function's defaults and body (`Program::funs`), a local function's as a function of its own;
    /// - a class's roots (`dump_class_roots`), a local class's as one class of its own (`Program::classes`);
    /// - the top-level vals (`Program::top_vals`), under the module of their file and package (`file_module`);
    /// - an inline method's definition (`Worker::inline_definitions`): its defaults, its body, the trees of the names
    ///   its blocks bind to a value's member (`aliases`), and the roots of the classes it makes (`classes`), whose
    ///   methods are functions of the program, named here and printed as functions;
    /// - an annotation's tree as typed (`Capture::annotations`), in a build that captures;
    /// - after the units, each quote (`Program::quotes`: its body, its holes, its types and its `Quotes`) and quote
    ///   pattern (`Program::quote_pats`), by its number, which no file holds.
    /// Every definition of a file that is no program file's is left out (the std's, a library's).
    fn dump_roots(&self) -> (Vec<String>, Vec<Def>) {
        let mut unit_of = BTreeMap::new();
        let mut units = Vec::new();
        for (i, src) in self.files.as_slice().iter().enumerate() {
            if self.is_program_file(FileId(i as u32)) {
                let pkg = self.file_pkgs.get(i).copied().unwrap_or(ROOT_PKG);
                let pkg = if pkg == ROOT_PKG { "<empty>".to_string() } else { self.pkg_path(pkg) };
                unit_of.insert(i, units.len());
                units.push(format!("unit {}, package {pkg}", src.path));
            }
        }
        let unit = |file: FileId| unit_of.get(&(file.0 as usize)).copied();
        let params = |ps: &[SymId]| ps.iter().map(|&p| self.name_str(self.syms.sym(p).name)).collect::<Vec<_>>().join(", ");
        let defaults = |ds: &[Option<TExprId>], roots: &mut Vec<(String, Part)>| {
            for (k, d) in ds.iter().enumerate() {
                if let Some(d) = *d {
                    roots.push((format!("default {}", k + 1), Part::Expr(d)));
                }
            }
        };
        let mut defs = Vec::new();
        for i in 0..self.prog.funs.len() {
            let f = &self.prog.funs[i];
            let info = self.syms.sym(f.sym);
            let Some(u) = unit(info.file) else { continue };
            let mut roots = Vec::new();
            defaults(&f.defaults, &mut roots);
            if let Some(b) = f.body {
                roots.push(("body".into(), Part::Expr(b)));
            }
            if !roots.is_empty() {
                let head = format!("def {}({})", self.dump_member(f.sym), params(&f.params));
                defs.push(Def { unit: u, file: Some(info.file), start: info.span.start, head, roots });
            }
        }
        for i in 0..self.prog.classes.len() {
            let c = &self.prog.classes[i];
            let info = self.syms.class(c.id);
            let Some(u) = unit(info.file) else { continue };
            let mut roots = Vec::new();
            self.dump_class_roots(c, "", &mut roots);
            if !roots.is_empty() {
                defs.push(Def { unit: u, file: Some(info.file), start: info.span.start, head: format!("class {}", self.dump_class(c.id)), roots });
            }
        }
        // The top-level vals, each under the module its file and package have (`<file>$package`).
        let mut modules: BTreeMap<(usize, u32, String), Vec<(u32, String, TExprId)>> = BTreeMap::new();
        for (sym, e) in self.prog.top_vals.all() {
            let info = self.syms.sym(sym);
            let Some(u) = unit(info.file) else { continue };
            let head = match info.owner {
                Owner::Package(p) => match self.file_module(info.file, p) {
                    Some(m) => (self.syms.class(m).span.start, format!("object {}", self.dump_class(m))),
                    None => (0, format!("package {} (no module of its file)", self.pkg_path(p))),
                },
                Owner::Class(c) => (self.syms.class(c).span.start, format!("object {}", self.dump_class(c))),
                Owner::Local => (info.span.start, "a block".to_string()),
            };
            let kind = match info.kind {
                SymKind::Given => "given",
                SymKind::Var => "var",
                _ => "val",
            };
            let label = format!("{kind} {}", self.name_str(info.name));
            modules.entry((u, head.0, head.1)).or_default().push((info.span.start, label, e));
        }
        for ((u, start, head), mut vals) in modules {
            // By place and label alone: an expression's id is no order.
            vals.sort_by(|a, b| (a.0, &a.1).cmp(&(b.0, &b.1)));
            let file = self.files.as_slice().iter().enumerate().filter(|(i, _)| unit_of.get(i) == Some(&u)).map(|(i, _)| FileId(i as u32)).next();
            let roots = vals.into_iter().map(|(_, label, e)| (label, Part::Expr(e))).collect();
            defs.push(Def { unit: u, file, start, head, roots });
        }
        // The inline methods' definitions, each with its body typed once and the classes it makes.
        for (&sym, d) in self.inline_definitions.iter() {
            let info = self.syms.sym(sym);
            let Some(u) = unit(info.file) else { continue };
            let mut roots = Vec::new();
            defaults(&d.defaults, &mut roots);
            if let Some(b) = d.body {
                roots.push(("body".into(), Part::Expr(b)));
            }
            // Its default getters' own trees, through the getter table (`Worker::getters`, `Worker::val_init`): what a
            // call that takes a default reads, beside the definition check's typing of the defaults above.
            let of = DefaultOf::Method(sym);
            for k in 0..self.getters.count.get(&of).copied().unwrap_or(0) {
                if let Some(&e) = self.getters.of.get(&(of, k)).and_then(|g| self.val_init.get(g)) {
                    roots.push((format!("default getter {}", k + 1), Part::Expr(e)));
                }
            }
            for a in &d.aliases {
                roots.push((format!("alias {}", self.dump_member(a.local)), Part::Expr(a.tree)));
            }
            for c in &d.classes {
                let prefix = format!("class {}: ", self.dump_class(c.id));
                for &m in c.methods.iter().chain(&c.ctors).chain(c.mirror_members()) {
                    let f = &self.prog.funs[m.idx()];
                    let held = if f.body.is_some() || f.defaults.iter().any(Option::is_some) { "its body apart" } else { "no body" };
                    roots.push((format!("{prefix}method {} ({held})", self.dump_member(f.sym)), Part::Label));
                }
                self.dump_class_roots(c, &prefix, &mut roots);
            }
            if !roots.is_empty() {
                let head = format!("inline def {}({})", self.dump_member(sym), params(&d.params));
                defs.push(Def { unit: u, file: Some(info.file), start: info.span.start, head, roots });
            }
        }
        // The annotations' trees, in a build that captures them, each at its `new`.
        if let Some(capture) = self.prog.capture.as_deref() {
            for (&(file, at), &e) in &capture.annotations {
                let Some(u) = unit(file) else { continue };
                let start = self.ast(file).expr_span(at).start;
                defs.push(Def { unit: u, file: Some(file), start, head: "annotation".into(), roots: vec![("tree".into(), Part::Expr(e))] });
            }
        }
        let after = units.len();
        for i in 0..self.prog.quotes.len() {
            let q = &self.prog.quotes[i];
            let mut roots = Vec::new();
            if let Some(b) = q.body {
                roots.push(("body".into(), Part::Expr(b)));
            }
            for &(s, e) in &q.holes {
                roots.push((format!("hole {}", self.dump_member(s)), Part::Expr(e)));
            }
            for &(p, e) in &q.types {
                roots.push((format!("type {}", self.name_str(self.syms.tparam(p).name)), Part::Expr(e)));
            }
            if let Some(e) = q.quotes {
                roots.push(("quotes".into(), Part::Expr(e)));
            }
            defs.push(Def { unit: after, file: None, start: i as u32, head: format!("quote {i}"), roots });
        }
        for i in 0..self.prog.quote_pats.len() {
            let q = &self.prog.quote_pats[i];
            let mut roots = Vec::new();
            if let Some(b) = q.body {
                roots.push(("body".into(), Part::Expr(b)));
            }
            for &(p, e) in &q.types {
                roots.push((format!("type {}", self.name_str(self.syms.tparam(p).name)), Part::Expr(e)));
            }
            if let Some(e) = q.quotes {
                roots.push(("quotes".into(), Part::Expr(e)));
            }
            defs.push(Def { unit: after + 1, file: None, start: i as u32, head: format!("quote pattern {i}"), roots });
        }
        (units, defs)
    }

    /// A class's roots, of a class of the program and of a class an inline definition holds alike, each label after
    /// `prefix`: the statements before its parent's arguments (`parent_prelude`) and those arguments
    /// (`parent_args`), the arguments a Java-style enum's constructor adds to them (`java_enum`), its constructor's
    /// defaults, its initialisers in their order (a field's, a statement, an ancestor trait's call with its prelude
    /// and its arguments) and its constant vals' literals (`TClassLists::constants`).
    fn dump_class_roots(&self, c: &crate::tir::TClass, prefix: &str, roots: &mut Vec<(String, Part)>) {
        if !c.parent_prelude.is_empty() {
            roots.push((format!("{prefix}parent prelude"), Part::Stmts(c.parent_prelude)));
        }
        if let Some(args) = c.parent_args {
            for &a in self.prog.expr_list(args) {
                roots.push((format!("{prefix}parent argument"), Part::Expr(a)));
            }
        }
        if let Some(k) = c.java_enum {
            for &a in self.prog.expr_list(k.added_args(c.parent_args)) {
                roots.push((format!("{prefix}Java enum argument"), Part::Expr(a)));
            }
        }
        for (k, d) in c.ctor_defaults.iter().enumerate() {
            if let Some(d) = *d {
                roots.push((format!("{prefix}constructor default {}", k + 1), Part::Expr(d)));
            }
        }
        for init in &c.init {
            match *init {
                TInit::Field(s, e) => roots.push((format!("{prefix}field {}", self.name_str(self.syms.sym(s).name)), Part::Expr(e))),
                TInit::Stmt(e) => roots.push((format!("{prefix}statement"), Part::Expr(e))),
                TInit::Parent(t, call) => roots.push((format!("{prefix}parent {}", self.dump_class(t)), Part::Call(call.prelude, call.args))),
            }
        }
        if let Some(lists) = c.lists.as_deref() {
            for &(s, e) in &lists.constants {
                roots.push((format!("{prefix}constant {}", self.name_str(self.syms.sym(s).name)), Part::Expr(e)));
            }
        }
    }

    /// A file's path as the build holds it.
    fn dump_path(&self, file: FileId) -> String {
        self.files.as_slice().get(file.0 as usize).map_or_else(|| "<no file>".to_string(), |s| s.path.clone())
    }

    /// The line and column of an offset of a file the build holds the text of; (0, 0) in one it holds none of.
    fn dump_line_col(&self, file: FileId, offset: u32) -> (usize, usize) {
        let Some(src) = self.files.as_slice().get(file.0 as usize) else { return (0, 0) };
        let upto = &src.text.as_bytes()[..(offset as usize).min(src.text.len())];
        let line = upto.iter().filter(|&&b| b == b'\n').count() + 1;
        let col = upto.len() - upto.iter().rposition(|&b| b == b'\n').map_or(0, |p| p + 1) + 1;
        (line, col)
    }

    /// A definition's place: its file, line and column; `elsewhere` in a file the build does not hold (a body read
    /// from a library's products).
    fn dump_place(&self, file: FileId, offset: u32) -> String {
        if self.files.as_slice().get(file.0 as usize).is_none() {
            return "elsewhere".into();
        }
        let (line, col) = self.dump_line_col(file, offset);
        format!("{}:{line}:{col}", self.dump_path(file))
    }

    /// A class by its whole owner path: its packages and enclosing classes; a local class (whose owner the program
    /// does not hold, `Owner::Local`) by its definition's place.
    fn dump_class(&self, c: ClassId) -> String {
        let info = self.syms.class(c);
        let name = self.name_str(info.name);
        match info.owner {
            Owner::Class(o) => format!("{}.{name}", self.dump_class(o)),
            Owner::Package(p) if p != ROOT_PKG => format!("{}.{name}", self.pkg_path(p)),
            Owner::Package(_) => name,
            Owner::Local => format!("{name}({})", self.dump_place(info.file, info.span.start)),
        }
    }

    /// A member by its whole owner path, as `dump_class`; a local (`Owner::Local`) by its definition's place.
    fn dump_member(&self, s: crate::types::SymId) -> String {
        let info = self.syms.sym(s);
        let name = self.name_str(info.name);
        match info.owner {
            Owner::Class(c) => format!("{}.{name}", self.dump_class(c)),
            Owner::Package(p) if p != ROOT_PKG => format!("{}.{name}", self.pkg_path(p)),
            Owner::Package(_) => name,
            Owner::Local => format!("{name}({})", self.dump_place(info.file, info.span.start)),
        }
    }

    fn dump_span(&self, e: TExprId, file: &str) -> String {
        match self.prog.span_of(e) {
            Some((f, sp)) => {
                if self.files.as_slice().get(f.0 as usize).is_none() {
                    return "elsewhere".into();
                }
                let path = self.dump_path(f);
                let (l1, c1) = self.dump_line_col(f, sp.start);
                let (l2, c2) = self.dump_line_col(f, sp.end);
                let at = if path == file { String::new() } else { format!("{path}:") };
                format!("{at}{l1}:{c1}-{l2}:{c2}")
            }
            None => "synthetic".into(),
        }
    }

    fn dump_pat(&self, p: TPatId) -> String {
        match self.prog.pats[p.idx()] {
            TPat::Wildcard => "_".into(),
            TPat::Bind(s, inner) => {
                let n = self.name_str(self.syms.sym(s).name);
                match inner {
                    Some(i) => format!("{n} @ {}", self.dump_pat(i)),
                    None => n,
                }
            }
            TPat::Test(_, t, inner) => format!("{}: {}", self.dump_pat(inner), self.show_as_held(t)),
            TPat::Equals(..) => "== <expr>".into(),
            TPat::Class(c, _, _, ps) => {
                let parts: Vec<TPatId> = self.prog.pat_list(ps).to_vec();
                let inner: Vec<String> = parts.into_iter().map(|q| self.dump_pat(q)).collect();
                format!("{}({})", self.dump_class(c), inner.join(", "))
            }
            TPat::Alt(ps) => {
                let parts: Vec<TPatId> = self.prog.pat_list(ps).to_vec();
                parts.into_iter().map(|q| self.dump_pat(q)).collect::<Vec<_>>().join(" | ")
            }
            TPat::Seq(ps, rest) => {
                let parts: Vec<TPatId> = self.prog.pat_list(ps).to_vec();
                let mut inner: Vec<String> = parts.into_iter().map(|q| self.dump_pat(q)).collect();
                if let Some(r) = rest {
                    inner.push(format!("{}*", self.dump_pat(r)));
                }
                format!("Seq({})", inner.join(", "))
            }
            TPat::Unapply(s, _, inner) => format!("{}({})", self.dump_member(s), self.dump_pat(inner)),
        }
    }

    /// Whether the type holds inference variables, following each instantiated one to its instance.
    fn held_vars(&self, t: TypeId) -> Held {
        let mut held = Held::None;
        let (mut todo, mut seen) = (vec![t], std::collections::HashSet::new());
        while let Some(x) = todo.pop() {
            if !self.types.has_vars(x) || !seen.insert(x) {
                continue;
            }
            if let Type::Var(v) | Type::AppVar(v, _) = self.types.get(x) {
                match self.tvars[v].inst {
                    Some(i) => {
                        held = Held::Instantiated;
                        todo.push(i);
                    }
                    None => return Held::Open,
                }
            }
            self.types.parts(x, &mut todo);
        }
        held
    }

    fn dump_node(&self, e: TExprId, depth: usize, file: &str, out: &mut Out) {
        out.seen.insert(e);
        let node = self.prog.expr(e);
        let ty = self.prog.type_of(e);
        let shown = match ty {
            Some(t) => self.show_as_held(t),
            None => "<no type>".into(),
        };
        let (kind, detail, mut kids): (&'static str, String, Vec<(String, TExprId)>) = self.dump_parts(node);
        let entry = out.nodes.entry(kind).or_insert((0, 0));
        entry.0 += 1;
        if ty.is_none() {
            entry.1 += 1;
        }
        match ty.map_or(Held::None, |t| self.held_vars(t)) {
            Held::None => {}
            Held::Instantiated => out.vars.entry(kind).or_insert((0, 0)).0 += 1,
            Held::Open => out.vars.entry(kind).or_insert((0, 0)).1 += 1,
        }
        if out.records {
            out.next += 1;
            let me = out.next;
            let parent = out.parent.last().copied().unwrap_or(0);
            let span = self.dump_span(e, file);
            out.text.push_str(&format!("{me}\t{parent}\t{kind}\t{}\t{}\t{}\n", escaped(&detail), escaped(&shown), escaped(&span)));
            out.parent.push(me);
            self.dump_extras(node, depth + 1, file, out);
            for (_label, k) in kids.drain(..) {
                self.dump_node(k, depth + 1, file, out);
            }
            out.parent.pop();
            return;
        }
        let pad = "  ".repeat(depth);
        let detail = if detail.is_empty() { String::new() } else { format!(" {detail}") };
        out.text.push_str(&format!("{pad}{kind}{detail} : {shown}  @{}\n", self.dump_span(e, file)));
        self.dump_extras(node, depth + 1, file, out);
        for (label, k) in kids.drain(..) {
            if !label.is_empty() {
                out.note(depth + 1, &label);
            }
            self.dump_node(k, depth + 1 + usize::from(!label.is_empty()), file, out);
        }
    }

    /// The statements of a block, a match's cases, a try's parts: printed in place, each with its nodes.
    fn dump_extras(&self, node: TExpr, depth: usize, file: &str, out: &mut Out) {
        match node {
            TExpr::Block(stmts, _) => self.dump_stmts(stmts, depth, file, out),
            TExpr::Match(_, cases) => self.dump_cases(cases, "case", depth, file, out),
            TExpr::Try(i) => {
                let (body, cases, fin) = {
                    let t = &self.prog.tries[i as usize];
                    (t.body, t.cases, t.finalizer)
                };
                out.note(depth, "try");
                self.dump_node(body, depth + 1, file, out);
                self.dump_cases(cases, "catch", depth, file, out);
                if let Some(f) = fin {
                    out.note(depth, "finally");
                    self.dump_node(f, depth + 1, file, out);
                }
            }
            _ => {}
        }
    }

    /// A list of statements, a block's or a prelude's, each with its nodes.
    fn dump_stmts(&self, stmts: ListRef, depth: usize, file: &str, out: &mut Out) {
        let stmts: Vec<TStmt> = self.prog.stmt_list(stmts).to_vec();
        for s in stmts {
            match s {
                TStmt::Expr(x) => self.dump_node(x, depth, file, out),
                TStmt::Val(sym, x) => {
                    out.note(depth, &format!("val {}", self.dump_member(sym)));
                    self.dump_node(x, depth + 1, file, out);
                }
                TStmt::Fun(f) => {
                    let sym = self.prog.funs[f.idx()].sym;
                    out.note(depth, &format!("local def {} (its body apart)", self.dump_member(sym)));
                }
                TStmt::Pat(p, x, form) => {
                    out.note(depth, &format!("pattern val {} ({form:?})", self.dump_pat(p)));
                    self.dump_node(x, depth + 1, file, out);
                }
            }
        }
    }

    /// The cases of a match and the catches of a try, one walk for both (`word` names which): each case's pattern, its
    /// guard where it has one, and its body.
    fn dump_cases(&self, cases: ListRef, word: &str, depth: usize, file: &str, out: &mut Out) {
        let cases: Vec<crate::tir::TCase> = self.prog.case_list(cases).to_vec();
        for c in cases {
            out.note(depth, &format!("{word} {}", self.dump_pat(c.pat)));
            if let Some(g) = c.guard {
                out.note(depth, "guard");
                self.dump_node(g, depth + 2, file, out);
            }
            self.dump_node(c.body, depth + 1, file, out);
        }
    }

    fn dump_parts(&self, node: TExpr) -> (&'static str, String, Vec<(String, TExprId)>) {
        let list = |w: &Worker, l| w.prog.expr_list(l).iter().map(|&x| (String::new(), x)).collect::<Vec<_>>();
        let variant = |d: String| d.split(|c: char| c == '(' || c == ' ' || c == '{').next().unwrap_or("").to_string();
        match node {
            TExpr::Int(v) => ("Int", v.to_string(), vec![]),
            TExpr::Long(v) => ("Long", format!("{v}L"), vec![]),
            TExpr::Double(v) => ("Double", format!("{v:?}"), vec![]),
            TExpr::Bool(v) => ("Bool", v.to_string(), vec![]),
            // A code unit that is no character alone (a surrogate) by its number, as `\uXXXX`.
            TExpr::Char(v) => ("Char", char::from_u32(v as u32).map_or_else(|| format!("'\\u{v:04x}'"), |c| format!("{c:?}")), vec![]),
            TExpr::Str(r) => ("Str", format!("{:?}", self.prog.strings[r.idx()]), vec![]),
            TExpr::Unit => ("Unit", String::new(), vec![]),
            TExpr::Null => ("Null", String::new(), vec![]),
            TExpr::This => ("This", String::new(), vec![]),
            TExpr::Super(t) => ("Super", variant(format!("{t:?}")), vec![]),
            TExpr::Local(s) => ("Local", self.dump_member(s), vec![]),
            TExpr::Static(s) => ("Static", format!("-> {}", self.dump_member(s)), vec![]),
            TExpr::Module(c) => ("Module", self.dump_class(c), vec![]),
            TExpr::Field(r, s) => ("Field", format!("-> {}", self.dump_member(s)), vec![(String::new(), r)]),
            TExpr::CallStatic(s, args) => ("CallStatic", format!("-> {}", self.dump_member(s)), list(self, args)),
            TExpr::CallMethod(r, s, args) => {
                let mut k = vec![("receiver".to_string(), r)];
                k.extend(list(self, args));
                ("CallMethod", format!("-> {}", self.dump_member(s)), k)
            }
            TExpr::CallClosure(f, args) => {
                let mut k = vec![("function".to_string(), f)];
                k.extend(list(self, args));
                ("CallClosure", String::new(), k)
            }
            TExpr::New(c, args) => ("New", self.dump_class(c), list(self, args)),
            TExpr::NewVia(s, args) => ("NewVia", format!("-> {}", self.dump_member(s)), list(self, args)),
            TExpr::Lambda(params, body) => {
                let ps: Vec<String> = self.prog.sym_list(params).to_vec().into_iter().map(|p| self.dump_member(p)).collect();
                ("Lambda", format!("({})", ps.join(", ")), vec![(String::new(), body)])
            }
            TExpr::If(c, t, f) => {
                let mut k = vec![(String::new(), c), (String::new(), t)];
                if let Some(f) = f {
                    k.push((String::new(), f));
                }
                ("If", String::new(), k)
            }
            TExpr::While(c, b) => ("While", String::new(), vec![(String::new(), c), (String::new(), b)]),
            TExpr::Block(_, r) => ("Block", String::new(), vec![("result".to_string(), r)]),
            TExpr::Assign(a, b) => ("Assign", String::new(), vec![(String::new(), a), (String::new(), b)]),
            TExpr::Match(s, _) => ("Match", String::new(), vec![("scrutinee".to_string(), s)]),
            TExpr::Prim(op, a, b) => ("Prim", format!("{op:?}"), vec![(String::new(), a), (String::new(), b)]),
            TExpr::Unary(op, a) => ("Unary", format!("{op:?}"), vec![(String::new(), a)]),
            TExpr::StrConcat(l) => ("StrConcat", String::new(), list(self, l)),
            TExpr::ToStr(a, conv) => ("ToStr", format!("{conv:?}"), vec![(String::new(), a)]),
            TExpr::Js(t, args) => ("Js", format!("{:?}", self.prog.strings[t.idx()]), list(self, args)),
            TExpr::TypeTest(a, _, t) => ("TypeTest", self.show_as_held(t), vec![(String::new(), a)]),
            TExpr::Cast(a, op, t) => {
                let to = self.show_as_held(t);
                ("Cast", format!("{} to {to}", variant(format!("{op:?}"))), vec![(String::new(), a)])
            }
            TExpr::ClassOf(c, dims) => ("ClassOf", format!("{}{}", self.dump_class(c), "[]".repeat(dims as usize)), vec![]),
            TExpr::SeqLit(l) => ("SeqLit", String::new(), list(self, l)),
            TExpr::ArrayLit(l) => ("ArrayLit", String::new(), list(self, l)),
            TExpr::Index(a, i) => ("Index", i.to_string(), vec![(String::new(), a)]),
            TExpr::JsImport(i) => {
                let import = self.prog.js_imports[i as usize];
                ("JsImport", format!("{:?} {:?}", self.name_str(import.module), self.name_str(import.name)), vec![])
            }
            TExpr::JsGlobal(n, b) => ("JsGlobal", format!("{}{}", self.name_str(n), if b { " (call)" } else { "" }), vec![]),
            TExpr::JsSelect(a, n) => ("JsSelect", self.name_str(n), vec![(String::new(), a)]),
            TExpr::ObjLit(l) => ("ObjLit", String::new(), list(self, l)),
            TExpr::Spread(a) => ("Spread", String::new(), vec![(String::new(), a)]),
            TExpr::Return(a) => ("Return", String::new(), vec![(String::new(), a)]),
            TExpr::Throw(a, b) => ("Throw", if b { "(wrapped)".into() } else { String::new() }, vec![(String::new(), a)]),
            TExpr::Try(_) => ("Try", String::new(), vec![]),
            TExpr::Default(of, i, args) => {
                let of = match of {
                    DefaultOf::Method(s) => self.dump_member(s),
                    DefaultOf::Ctor(c) => format!("{}.<init>", self.dump_class(c)),
                };
                ("Default", format!("{of} #{}", i & !crate::tir::DEFAULT_RECEIVER), list(self, args))
            }
            TExpr::Splice(a) => ("Splice", String::new(), vec![(String::new(), a)]),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::symbols::ROOT_PKG;
    use crate::typer::TVarInfo;

    /// A whole typed program with generic applications, inferred arguments and closures, dumped in both forms under
    /// the dump's own check (the store's and the variable table's lengths before and after), plain and under
    /// semantic typing, whose retained forms are what a canonical read could make types of.
    #[test]
    fn a_whole_program_is_dumped_making_nothing() {
        const PROGRAM: &str = "object Main {\n  case class Box[A](a: A)\n  type Pair[A] = (A, A)\n  def twice[A](f: A => A, a: A): A = f(f(a))\n  def pair[A](a: A): Pair[A] = (a, a)\n  def main(args: Array[String]): Unit = {\n    val xs = List(1, 2, 3).map(x => Box(x)).filter(_.a > 1)\n    val m: Map[String, List[Box[Double]]] = Map(\"a\" -> List(Box(1.0)))\n    val p = pair(xs.headOption.map(_.a).getOrElse(0))\n    println(twice[Int](_ + 1, p._1) + xs.size + m.size)\n  }\n}\n";
        for flags in [&[][..], &["--semantic-types"][..]] {
            for form in [Form::Tree, Form::Nodes] {
                let to = std::env::temp_dir().join(format!("teq-dump-whole-{}-{}-{:?}.txt", std::process::id(), flags.len(), form));
                let asked = Asked { to: to.to_string_lossy().into_owned(), form };
                let written = crate::with_typed_program("dump-whole", PROGRAM, flags, |w| w.write_typed_tree(&asked).map_err(|e| e.to_string()));
                let text = std::fs::read_to_string(&to).unwrap_or_default();
                let _ = std::fs::remove_file(&to);
                assert_eq!(written, Ok(()), "{flags:?} {form:?}");
                assert!(text.contains("twice") && text.contains("Box"), "{flags:?} {form:?}: the dump holds the program: {text}");
            }
        }
    }

    /// The roots as the program holds them, under the dump's own checks (it makes nothing, and every initialiser
    /// `Worker::val_init` holds is a node it printed): a catch's guard, a member by its packages, a top-level val
    /// under its file's module, an inline method's definition with its default, its default getter and the class it
    /// makes, and a local by its definition's place.
    #[test]
    fn the_roots_are_printed_as_held() {
        const PROGRAM: &str = "package a { object X { def f: Int = 1 } }\npackage b { object X { def f: Int = 2 } }\ntrait T { def name: String }\nval top = 3\nobject Main {\n  inline def made(x: Int = 4): T = new T { def name = \"n\" + x }\n  def main(args: Array[String]): Unit = {\n    val r = try { throw new Exception(\"e\") } catch { case _: Exception if a.X.f == 1 => b.X.f; case _: Throwable => 0 }\n    println(r + made().name.length + top)\n  }\n}\n";
        for form in [Form::Tree, Form::Nodes] {
            let to = std::env::temp_dir().join(format!("teq-dump-roots-{}-{:?}.txt", std::process::id(), form));
            let asked = Asked { to: to.to_string_lossy().into_owned(), form };
            let written = crate::with_typed_program("dump-roots", PROGRAM, &[], |w| w.write_typed_tree(&asked).map_err(|e| e.to_string()));
            let text = std::fs::read_to_string(&to).unwrap_or_default();
            let _ = std::fs::remove_file(&to);
            assert_eq!(written, Ok(()), "{form:?}");
            for held in ["unit ", "guard", "a.X.f", "b.X.f", "$package", "val top", "inline def Main.made(x)", "default 1", "default getter 1", "method ", "val r(", "dump-roots.scala:8:9)"] {
                assert!(text.contains(held), "{form:?}: the dump holds {held:?}: {text}");
            }
        }
    }

    /// The dump's check fails where the program holds an initialiser none of its roots reaches: a val's entry of
    /// `Worker::val_init` that no root holds is named, and nothing is written.
    #[test]
    fn an_initialiser_no_root_reaches_is_its_failure() {
        crate::with_typed_program("dump-lost", "object Main { val x: Int = 1 }\n", &[], |w| {
            let name = w.interner.intern("x");
            let (&x, _) = w.val_init.iter().find(|(s, _)| w.syms.sym(**s).name == name).expect("the val x's initialiser");
            let planted = w.prog.add(TExpr::Int(2));
            w.val_init.insert(x, planted);
            let to = std::env::temp_dir().join(format!("teq-dump-lost-{}.txt", std::process::id()));
            let asked = Asked { to: to.to_string_lossy().into_owned(), form: Form::Tree };
            let r = w.write_typed_tree(&asked);
            let wrote = to.exists();
            let _ = std::fs::remove_file(&to);
            let e = r.expect_err("an initialiser no root reaches");
            assert_eq!(e.kind(), std::io::ErrorKind::InvalidData);
            assert!(e.to_string().starts_with(LOST) && e.to_string().contains("Main.x"), "{e}");
            assert!(!wrote, "a failing dump writes nothing");
        });
    }

    /// The dump's check fails where its print would make a type: a type made between the two reads is named.
    #[test]
    fn a_type_made_during_the_dump_is_its_failure() {
        crate::with_typed_program("dump-made", "object Main { def f[A](a: A): A = a }\n", &[], |w| {
            let to = std::env::temp_dir().join(format!("teq-dump-made-{}.txt", std::process::id()));
            let asked = Asked { to: to.to_string_lossy().into_owned(), form: Form::Tree };
            PLANT_MAKE.with(|p| p.set(true));
            let r = w.write_typed_tree(&asked);
            PLANT_MAKE.with(|p| p.set(false));
            let wrote = to.exists();
            let _ = std::fs::remove_file(&to);
            let e = r.expect_err("a type made during the dump");
            assert_eq!(e.kind(), std::io::ErrorKind::InvalidData);
            assert!(e.to_string().starts_with(MADE), "{e}");
            assert!(!wrote, "a failing dump writes nothing");
        });
    }

    /// A record of the records form holds no tab, line end or backslash of a name's own.
    #[test]
    fn a_record_escapes_what_would_break_it() {
        assert_eq!(escaped("a\tb\nc\\d\re"), "a\\tb\\nc\\\\d\\re");
        assert!(matches!(escaped("Local x(2:18)"), Cow::Borrowed(_)));
    }

    /// The dump's printer reads an instantiated variable's instance where the walk meets the variable, prints an open
    /// variable with no kept place as `?` alone, and makes no type: the store holds as many types after it.
    #[test]
    fn the_held_printer_follows_instances_and_makes_nothing() {
        crate::with_typed_program("dump-held", "class Box[A]\n", &[], |w| {
            let name = w.interner.intern("Box");
            let class = w.syms.entry_named(w.interner, ROOT_PKG, name).and_then(|e| e.class).expect("the class Box");
            let int = w.b.t_int;
            let (var, v) = w.fresh_var_id();
            w.tvars[v].inst = Some(int);
            let boxed = w.types.class(class, &[var]);
            let ctor = w.types.mk(Type::Ctor(class));
            let (_, f) = w.fresh_var_id();
            w.tvars[f].inst = Some(ctor);
            let args = w.types.list(&[int]);
            let applied = w.types.mk(Type::AppVar(f, args));
            let index = w.tvars.len();
            w.tvars.push(TVarInfo::default());
            let unplaced = w.tvars.id(index);
            let open = w.types.mk(Type::Var(unplaced));
            let (named, n) = w.fresh_var_id();
            w.tvars[n].name = Some(w.interner.intern("A"));
            let before = w.types.len();
            assert_eq!(w.show_as_held(boxed), "Box[Int]");
            assert_eq!(w.show_as_held(applied), "Box[Int]");
            assert_eq!(w.show_as_held(open), "?");
            assert_eq!(w.show_as_held(named), "A", "an open variable by its type parameter's name");
            assert_eq!(w.types.len(), before, "the dump's printer made a type");
            assert!(!w.show_held.get(), "the printer's mode outlives the dump's print");
            // The walk of every other caller: the variables as they are, the open one by its index.
            let mut plain = String::new();
            w.show_into(boxed, &mut plain, false);
            assert!(plain.starts_with("Box[?"), "{plain}");
            plain.clear();
            w.show_into(open, &mut plain, false);
            assert_eq!(plain, format!("?{}", unplaced.index()));
        });
    }
}
