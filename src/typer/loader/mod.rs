//! Classes and members read from the TASTy files of `--classpath`. A package lists its classes
//! from the jars' central directories and enters one when a lookup names it; a class decodes
//! its header and enters its members when it is completed; a member decodes its signature when
//! `sig_of` asks for it. Nothing is read for what the program does not touch.

pub mod attach;
pub mod bodies;
pub mod compile;
pub mod declared;
pub mod javaclass;
mod package_objects;
pub mod occurrences;
pub mod places;
mod provenance;
pub mod shapes;
mod super_accessors;
pub(super) mod types;

use super::profile::{About, Kind, Outcome};
use super::Worker;
use crate::arena::SharedMap;
use crate::ast::{mods, Mods};
use crate::classpath::{encode_name, Classpath, CpFile};
use crate::shared::SlabVec;
use crate::intern::{FxMap, Name};
use crate::names;
use crate::source::{FileId, Span};
use crate::symbols::*;
use crate::tasty::tags;
use crate::tasty::tree::{Addr, AnnotArg, Clause, Decoder, DefSig, Entry, Flags, TType};
use crate::tasty::TastyFile;
use crate::types::*;
use std::sync::Arc;

pub use javaclass::Java;
pub use types::MapCx;

/// The classpath's tables as the parallel typer's workers share them: every change is the
/// loader's lock holder's (`Worker::loaded_mut`), and what a worker
/// reads outside the lock is a structure whose readers take none (`SharedMap`, `SlabVec`): the
/// files opened, the classes, members and aliases entered, the access and target names, the inner
/// objects, the pseudo files' sources, Java's classes and placeholders, the products' places,
/// members and manifests. The rest, a `Vec` or an `FxMap` the holder changes, is read under the lock or after
/// the bodies.
pub struct Loaded {
    pub cp: Classpath,
    /// The pseudo file standing for each jar in diagnostics and `SymInfo::file`.
    pub jar_files: Vec<FileId>,
    /// The type aliases of a jar declared `private[p]`, which a wildcard import from outside
    /// `p` does not see (zio's `private[zio] type Callback` in its package object).
    pub qualified_private_aliases: SharedMap<AliasId, ()>,
    /// The aliases a pickle flags `private` without a qualifier, which a subclass does not
    /// inherit (`Worker::private_alias`).
    pub private_aliases: SharedMap<AliasId, ()>,
    /// The aliases a pickle flags `infix` (`SymUtils.isDeclaredInfix`, `infix.rs`).
    pub infix_aliases: SharedMap<AliasId, ()>,
    /// The `@implicitNotFound` text of a jar's class (`Worker::implicit_not_found_message`).
    pub implicit_not_found: SharedMap<ClassId, String>,
    /// The `@implicitNotFound` text of a parameter of a jar's method
    /// (`Worker::param_not_found_message`).
    pub param_not_found: SharedMap<SymId, String>,
    /// The members of a jar declared `private[p]` or `protected[p]`, with the simple name of `p`
    /// and whether they are `protected`.
    pub access_within: SharedMap<SymId, (Name, bool)>,
    /// The full name of a loaded member's qualifier where it is a package, the package the pickle names (dotty's
    /// `privateWithin`, a symbol): a deferred given's implementation keeps its declaration's (`dcl.copy`) wherever
    /// its class is.
    pub access_within_pkg: SharedMap<SymId, Name>,
    /// A loaded class's primary constructor's qualifier (`private[q]`, `protected[q]`): its simple name and, where
    /// it names a package, the package's full name, as `access_within` and `access_within_pkg` hold a member's.
    pub ctor_within: SharedMap<ClassId, (Name, Option<Name>)>,
    /// The library classes whose bridges were computed once their members were named.
    pub bridged: FxMap<ClassId, ()>,
    /// The member returning the enclosing instance of a class or trait nested in a class.
    /// The names `@targetName` gives members in the class files, read with their signatures.
    pub target_names: SharedMap<SymId, Name>,
    /// The `@targetName` of a product's member, which its class files do not carry but a pickle
    /// naming the member signs it with.
    pub product_target_names: SharedMap<SymId, Name>,
    /// The vars and vals `@volatile` marks, read with their signatures: a trait's, whose field
    /// a class of the program mixing it in holds (`ACC_VOLATILE`).
    pub volatile: SharedMap<SymId, ()>,
    /// The first file id that is a jar's: the jars' pseudo files follow the program's, and the
    /// pseudo files of library bodies follow them.
    jar_first: u32,
    /// Per package id, the index of its classpath package, `u32::MAX` for a package the jars
    /// hold nothing of.
    pkg_slots: Vec<u32>,
    pkg_states: Vec<PkgState>,
    /// The TASTy files opened, by index, each pushed whole by the lock holder: the entries never
    /// move, so a worker outside the lock reads the file whose index reached it (an `LClass`, an
    /// `LSym`, a `DeclRef`) while the holder pushes more (`Loaded::file`).
    pub files: SlabVec<LoadedFile>,
    /// Per loaded file, what the loader entered of it (`FileTables`): the lock holder's.
    pub tables: Vec<FileTables>,
    /// The files opened, by the lock holder, before their definitions are entered: its marker
    /// against entering one twice, read under the lock alone.
    file_index: FxMap<CpFile, u32>,
    /// The class files whose top-level definitions are entered into their package and
    /// published, marked at the end of the outermost hold that entered them
    /// (`Worker::loader_done`): what a lookup outside the lock takes for "nothing to enter".
    files_done: SharedMap<CpFile, ()>,
    pub classes: SharedMap<ClassId, LClass>,
    super_members: SharedMap<SymId, (Name, Option<u32>)>,
    pub syms: SharedMap<SymId, LSym>,
    pub aliases: SharedMap<AliasId, LAlias>,
    /// `scala.Predef`, whose members every file sees.
    pub predef: Option<ClassId>,
    /// Under `--std=scala-library` the builtin layer is all the std there is, and it meets the
    /// classpath: nothing of the jars binds to teq's std.
    pub scala_library: bool,
    /// `TEQ_CLASSPATH_DETAIL` is set: every class read, body typed and Java class absorbed is
    /// traced on stderr.
    pub detail: bool,
    /// The Java classes of the jars and the JDK.
    pub java: Java,
    /// The library's own classes behind a builtin of the same name (`scala.Tuple2`), entered
    /// without a place in their package, and the builtin each stands behind.
    shadowed: FxMap<(PkgId, Name), ClassId>,
    pub builtin_of: SharedMap<ClassId, ClassId>,
    entering_shadowed: bool,
    pub classes_completed: usize,
    pub signatures_decoded: usize,
    pub blocked_met: Vec<(String, u32)>,
    /// The pseudo files of the library bodies converted so far, after the program's files.
    pub body_sources: SlabVec<crate::source::SourceFile>,
    /// Per library body's pseudo file, the file of the jar its definition was read from.
    pub body_jars: SlabVec<FileId>,
    /// What the JavaScript backend compiled from the jars' bodies.
    pub bodies: compile::BodyStats,
    pub decoded_classes: FxMap<(u32, crate::tasty::tree::Addr), Arc<crate::tasty::terms::ClassDef>>,
    /// The declarations library bodies' selections name, as the typer resolved them
    /// (`declared.rs`): symbols of this shared region, the same for every worker.
    pub declared: SharedMap<crate::ast::DeclRef, declared::Declared>,
    /// Per loaded file asked for a place, its positions.
    pub positions: SharedMap<u32, Arc<places::FilePositions>>,
    /// The sources jars of the jars, opened for the places they attach and the documents they show.
    pub sources: places::SourcesLookup,
    /// The tokens the products' files record, composed with the build's own for the listing.
    pub tokens: provenance::Tokens,
    /// The library documents the language server was asked about, with the loaded files whose
    /// source each shows, how many files the loader had read then (`attach.rs`) and the
    /// occurrence index built over them (`occurrences.rs`).
    pub documents: FxMap<std::path::PathBuf, DocState>,
    /// Where the type parameters a document's index met are declared: their file and the
    /// address of their `TYPEPARAM`, which the attach path locates them by. Filled by the
    /// index alone.
    pub tparam_defs: FxMap<TParamId, (u32, Addr)>,
    /// Per jar of the class path, the TASTy entries by the source path their pickles record,
    /// built once per jar on the first document of the jar asked about (`attach.rs`), with the
    /// files and bytes read for it and its time in milliseconds.
    pub source_maps: FxMap<u16, Arc<FxMap<String, Vec<CpFile>>>>,
    pub source_map_stats: Vec<(u16, usize, usize, f64)>,
    /// The manifests of the product directories, by their entry of the class path, read once each:
    /// read outside the lock where a diagnostic is placed in a product's source (`product_source_of`).
    pub manifests: SharedMap<u16, Option<Arc<crate::products::Manifest>>>,
    /// Where the definitions converted from products stand in their sources,
    /// by pseudo file and definition: what the canonical order and the names made from
    /// positions take in the place of the pseudo file's. Read outside the lock (`anon.rs`).
    pub product_places: SharedMap<(FileId, crate::ast::DefId), ProductPlace>,
    /// The sources those places are in, each by its key and the token its producer recorded:
    /// read outside the lock by a place's index.
    pub product_sources: SlabVec<(String, u64)>,
    product_sources_by_token: FxMap<u64, Vec<u32>>,
    /// Per pseudo file of a product, its owning source.
    pub product_files: FxMap<FileId, u32>,
    /// The members of the products' `<file>$package` objects, which a converted target reads as
    /// the top-level definitions of their package, each with its object.
    /// Read outside the lock (`Worker::is_product_top_def`).
    pub product_package_members: SharedMap<SymId, ClassId>,
    /// The classes of those objects (an opaque type, a given's class), each with its object.
    pub product_package_classes: SharedMap<ClassId, ClassId>,
    /// Those objects, and whether their definitions were converted.
    pub product_packages: FxMap<ClassId, bool>,
    /// The top-level definitions of those objects' pseudo files checked so far.
    pub product_checked: FxMap<(FileId, crate::ast::DefId), ()>,
    /// The pseudo files of products whose expansions the typing replays (`ReaderTables::replay`):
    /// read outside the lock by every typing of an expression.
    pub replay_files: SharedMap<FileId, ()>,
    /// The methods those expansions expand, each with its source among `product_sources`:
    /// what puts an outlined function in its module.
    pub product_callee_sources: FxMap<SymId, u32>,
    /// The tree of a product's pickle each definition of a converted body stands for (its
    /// TASTy file and address), whose place a pickle holding an expansion of it writes.
    pub product_def_trees: FxMap<(FileId, crate::ast::DefId), (u32, Addr)>,
    /// The members of products' classes that scalac adds and teq's model of the class has not:
    /// the default getters, the vars' setters and a case companion's synthesized `apply`, which
    /// the release renaming leaves out.
    pub product_synthetics: FxMap<SymId, ()>,
    /// The members a pickle names by a default getter's name (dotty's `DefaultGetterName`), which
    /// a wildcard export leaves with their methods (`Namer.addWildcardForwarders`).
    pub default_getters: FxMap<SymId, ()>,
    /// The members a pickle marks `SYNTHETIC`, what the compiler made (a default getter, a case
    /// class's synthesized methods, a super accessor), which a wildcard export passes over as
    /// dotty's `PrivateOrSynthetic` does (`Namer.addWildcardForwarders`); kept apart from `Mods`,
    /// whose bits are all taken.
    pub synthetic_members: FxMap<SymId, ()>,
    /// The members a pickle marks `EXPORTED`, an export's forwarders, scalac's or another module
    /// of teq's, which reflection reports so (`Flags.Exported`), as the program's own.
    pub exported_members: FxMap<SymId, ()>,
    /// Per position of a jar member's signature that names a library class the lean std binds to
    /// one of its own (`STD_BINDINGS`, several names to one class), keyed by the parameter's symbol
    /// or, for the result, the member's: the std class with the name the pickle gave there, the
    /// declaration's signature position by position as the selection keeps it
    /// (`TreePickler.pickleTree` SELECTin).
    pub declared_names: FxMap<SymId, (ClassId, PkgId, crate::intern::Name)>,
    /// The classes of products that no conversion places, each with its place in its source,
    /// which orders it as the whole program's class: a SAM conversion's
    /// class (the lambda's place) and an enum's value case (its definition's point).
    pub product_class_places: FxMap<ClassId, (u32, u32)>,
}

/// A library document as the loader knows it: the loaded files whose source it shows, how many
/// files the loader had read when they were found (more read may add to them), and the
/// occurrence index built over those files.
#[derive(Default)]
pub struct DocState {
    pub read: usize,
    pub files: Vec<u32>,
    pub index: Option<Arc<occurrences::DocIndex>>,
}

/// A definition converted from a product, placed in its source: the source
/// (`Loaded::product_sources`), the byte offset of its start (an anonymous class's `new`), and
/// for an anonymous class the name its producer gave it.
#[derive(Clone, Debug)]
pub struct ProductPlace {
    pub source: u32,
    pub offset: u32,
    pub name: Option<String>,
}

/// `Loaded` as the workers share it: one instance, changed by the loader's lock holder through
/// `Worker::loaded_mut` while the others read the structures that take no lock.
pub struct LoadedCell(pub std::cell::UnsafeCell<Loaded>);

unsafe impl Sync for LoadedCell {}
unsafe impl Send for LoadedCell {}

impl std::ops::Deref for LoadedCell {
    type Target = Loaded;
    #[inline]
    fn deref(&self) -> &Loaded {
        unsafe { &*self.0.get() }
    }
}

impl LoadedCell {
    /// The tables for a change once the typer is done and nothing else reads them.
    pub fn get_mut(&self) -> &mut Loaded {
        unsafe { &mut *self.0.get() }
    }
}

/// What the loader knows of one package of the jars. The two name indexes are the classpath's
/// alone, built whole under the loader's lock on the first lookup that needs each and never
/// changed after, so a lookup outside the lock reads the one it finds; what the package's
/// entries hold is told by the completion marks (`Loaded::files_done`, `objects_done`).
struct PkgState {
    /// The TASTy files of the package by their encoded stem.
    names: std::sync::OnceLock<FxMap<Box<str>, CpFile>>,
    /// The Java class files of the package by their stem, Scala's left out.
    java_names: std::sync::OnceLock<FxMap<Box<str>, CpFile>>,
    /// `package.tasty` and `<file>$package.tasty`, whose members belong to the package.
    package_objects: Vec<CpFile>,
    /// The lock holder's marker, set before the objects are entered.
    objects_entered: bool,
    /// The objects entered and published (`Worker::loader_done`).
    objects_done: std::sync::atomic::AtomicBool,
}

/// A TASTy file the loader opened, as every worker reads it: what is fixed when it is opened,
/// pushed whole into `Loaded::files` and never changed.
pub struct LoadedFile {
    pub tasty: Arc<TastyFile>,
    pub cp: CpFile,
    pub file_id: FileId,
    /// teq's `TeqOrigins` section as read: what a product's generated names
    /// are made of.
    pub provenance: crate::tasty::origins::Found,
}

/// What the loader entered of a loaded file, by the address of each definition: the loader's
/// lock holder's, read and written under the lock, or with one worker (`Worker::file_tables`).
#[derive(Default)]
pub struct FileTables {
    /// The classes of the file by the address of their definition.
    pub classes: FxMap<Addr, ClassId>,
    /// Type parameters by the address of their `TYPEPARAM`: those of classes from when the
    /// class is entered, those of methods from when the signature is decoded.
    pub tparams: FxMap<Addr, TParamId>,
    pub terms: FxMap<Addr, SymId>,
    pub aliases: FxMap<Addr, AliasId>,
    pub packages: FxMap<u32, PkgId>,
}

#[derive(Clone, Copy)]
pub struct LClass {
    pub file: u32,
    pub addr: Addr,
    /// The value case of an enum stands for a class of its own, which has the val's type as
    /// its parent.
    pub value_case: bool,
}

#[derive(Clone, Copy)]
pub struct LSym {
    pub file: u32,
    pub addr: Addr,
    /// An `implicit def` with a leading explicit parameter: a conversion, which provides no
    /// instance on its own.
    pub conversion: bool,
}

#[derive(Clone, Copy)]
pub struct LAlias {
    pub file: u32,
    pub addr: Addr,
}

const NONE: u32 = u32::MAX;

impl Loaded {
    pub fn new(cp: Classpath, jar_files: Vec<FileId>, jdk_file: FileId, release: Option<u32>) -> Loaded {
        let pkg_states = cp.packages.iter().map(|_| PkgState { names: Default::default(), java_names: Default::default(), package_objects: Vec::new(), objects_entered: false, objects_done: Default::default() }).collect();
        let jar_first = jar_files.iter().chain(std::iter::once(&jdk_file)).map(|f| f.0).min().unwrap_or(u32::MAX);
        Loaded {
            cp,
            jar_files,
            qualified_private_aliases: SharedMap::new(),
            private_aliases: SharedMap::new(),
            infix_aliases: SharedMap::new(),
            implicit_not_found: SharedMap::new(),
            param_not_found: SharedMap::new(),
            access_within: SharedMap::new(),
            access_within_pkg: SharedMap::new(),
            ctor_within: SharedMap::new(),
            bridged: FxMap::default(),
            target_names: SharedMap::new(),
            product_target_names: SharedMap::new(),
            volatile: SharedMap::new(),
            jar_first,
            pkg_slots: Vec::new(),
            pkg_states,
            files: SlabVec::with_capacity(256),
            tables: Vec::new(),
            file_index: FxMap::default(),
            files_done: SharedMap::new(),
            classes: SharedMap::new(),
            syms: SharedMap::new(),
            aliases: SharedMap::new(),
            predef: None,
            scala_library: false,
            detail: std::env::var_os("TEQ_CLASSPATH_DETAIL").is_some(),
            java: Java::new(jdk_file, release),
            shadowed: FxMap::default(),
            builtin_of: SharedMap::new(),
            entering_shadowed: false,
            classes_completed: 0,
            signatures_decoded: 0,
            blocked_met: Vec::new(),
            body_sources: SlabVec::with_capacity(64),
            body_jars: SlabVec::with_capacity(64),
            bodies: compile::BodyStats::default(),
            decoded_classes: FxMap::default(),
            declared: SharedMap::new(),
            positions: SharedMap::new(),
            sources: Default::default(),
            tokens: Default::default(),
            documents: FxMap::default(),
            tparam_defs: FxMap::default(),
            source_maps: FxMap::default(),
            source_map_stats: Vec::new(),
            manifests: SharedMap::new(),
            product_places: SharedMap::new(),
            product_sources: SlabVec::with_capacity(16),
            product_sources_by_token: FxMap::default(),
            product_files: FxMap::default(),
            product_package_members: SharedMap::new(),
            product_package_classes: SharedMap::new(),
            product_packages: FxMap::default(),
            product_checked: FxMap::default(),
            replay_files: SharedMap::new(),
            product_callee_sources: FxMap::default(),
            product_def_trees: FxMap::default(),
            product_synthetics: FxMap::default(),
            default_getters: FxMap::default(),
            synthetic_members: FxMap::default(),
            super_members: SharedMap::default(),
            exported_members: FxMap::default(),
            declared_names: FxMap::default(),
            product_class_places: FxMap::default(),
        }
    }

    /// A library body's pseudo file counts as a jar file: its names see the classpath. Its text
    /// is one line per member, which diagnostics point into.
    pub fn add_body_file(&mut self, id: FileId, jar: FileId, path: String, key: String, text: String) {
        debug_assert!(id.0 >= self.jar_first);
        self.body_sources.push(crate::source::SourceFile { path, text, is_std: true, key });
        self.body_jars.push(jar);
    }

    /// The TASTy files of the package at `slot` by their encoded stem, built on the first
    /// lookup, by the loader's lock holder once the arenas are forked.
    fn pkg_names(&self, slot: usize) -> &FxMap<Box<str>, CpFile> {
        self.pkg_states[slot].names.get_or_init(|| {
            let mut names = FxMap::default();
            for &f in &self.cp.packages[slot].files {
                let stem = self.cp.stem(f);
                if stem != "package" && !stem.ends_with("$package") {
                    names.entry(stem.into()).or_insert(f);
                }
            }
            names
        })
    }

    /// The Java class files of the package at `slot` by their stem, once built.
    pub(super) fn java_names(&self, slot: usize) -> Option<&FxMap<Box<str>, CpFile>> {
        self.pkg_states[slot].java_names.get()
    }

    /// Marks what a hold finished as published, once the outermost hold has published it
    /// (`Worker::loader_done`).
    pub fn mark_done(&self, done: super::LoaderDone) {
        match done {
            super::LoaderDone::File(f) => {
                self.files_done.insert(f, ());
            }
            super::LoaderDone::Objects(slot) => self.pkg_states[slot].objects_done.store(true, std::sync::atomic::Ordering::Release),
            super::LoaderDone::JavaClass(c) => {
                self.java.absorbed_done.insert(c, ());
            }
            super::LoaderDone::JavaCtors(c) => {
                self.java.ctors_done.insert(c, ());
            }
            super::LoaderDone::JavaBuiltin(slot) => self.java.builtin_done[slot].store(true, std::sync::atomic::Ordering::Release),
        }
    }

    #[inline]
    pub fn slot(&self, p: PkgId) -> Option<usize> {
        match self.pkg_slots.get(p.idx()) {
            Some(&s) if s != NONE => Some(s as usize),
            _ => None,
        }
    }

    /// Whether a class was read from a directory of teq's products: another module's, whose
    /// class files are there already.
    pub fn is_product_class(&self, c: ClassId) -> bool {
        self.classes.get(&c).map_or(false, |lc| self.cp.is_products(self.file(lc.file).cp))
    }

    /// Whether a class was read from a Scala 2 library, which scalac marks `Scala2x`:
    /// scala-library's TASTy, whose attribute says so, or a Scala 2 jar's pickles.
    pub fn is_scala2_class(&self, c: ClassId) -> bool {
        self.classes.get(&c).map_or(false, |lc| {
            let f = self.file(lc.file);
            self.cp.is_scala2(f.cp) || f.tasty.has_attribute(crate::tasty::tags::attr::SCALA2_STANDARD_LIBRARY)
        })
    }

    /// Whether a class was read from a Scala 2 jar's pickle, which the reference reads by its
    /// `Scala2Unpickler` (scala-library's own TASTy is read as any TASTy).
    pub fn is_scala2_pickle_class(&self, c: ClassId) -> bool {
        self.classes.get(&c).map_or(false, |lc| self.cp.is_scala2(self.file(lc.file).cp))
    }

    /// Whether another module's class is one scalac made (an enum's or a case class's
    /// companion): teq's model of the program has no body for it, often no class at all.
    pub fn is_synthetic_product_class(&self, c: ClassId) -> bool {
        let Some(lc) = self.classes.get(&c) else { return false };
        if !self.cp.is_products(self.file(lc.file).cp) {
            return false;
        }
        let tasty = &self.file(lc.file).tasty;
        Decoder::new(tasty).class_sig(lc.addr).mods.flags.has(tags::SYNTHETIC)
    }

    /// Whether a member read from TASTy has a body: an `abstract override` is marked abstract
    /// and has one.
    pub fn has_body(&self, s: SymId) -> bool {
        let Some(ls) = self.syms.get(&s) else { return false };
        Decoder::new(&self.file(ls.file).tasty).def_sig(ls.addr).body.is_some()
    }

    pub fn is_loaded_class(&self, c: ClassId) -> bool {
        self.classes.contains_key(&c)
    }

    pub fn is_conversion(&self, s: SymId) -> bool {
        self.syms.get(&s).map_or(false, |l| l.conversion)
    }

    /// The loaded file `i`, read from any thread: its index reached the reader through what the
    /// lock holder published after the push.
    #[inline]
    pub fn file(&self, i: u32) -> &LoadedFile {
        self.files.get(i as usize)
    }

    /// Whether `f` stands for a jar: what is defined there is complete and checked already,
    /// and nothing of it is emitted.
    #[inline]
    pub fn is_jar(&self, f: FileId) -> bool {
        f.0 >= self.jar_first
    }

    pub fn note_blocked(&mut self, description: &str) {
        match self.blocked_met.iter_mut().find(|(d, _)| d == description) {
            Some((_, n)) => *n += 1,
            None => self.blocked_met.push((description.to_string(), 1)),
        }
    }

    /// What a check read from the jars, for `--time`.
    pub fn report(&self, report: &mut crate::report::Report, placeholder_name: impl Fn(ClassId) -> String) {
        let detail = std::env::var_os("TEQ_CLASSPATH_DETAIL").is_some();
        let s = &self.cp.stats;
        if s.jars_opened > 0 || self.classes_completed > 0 || !self.blocked_met.is_empty() {
            self.report_classpath(report.section("classpath"), detail);
        }
        if self.java.read_anything() {
            let section = report.section("Java");
            self.java.report(section);
            if detail {
                let mut named: Vec<String> = self.java.unread().map(placeholder_name).collect();
                named.sort();
                for n in named {
                    section.detail(format!("named but not read: {}", n));
                }
            }
        }
        self.report_bodies(report, detail);
    }

    fn report_classpath(&self, section: &mut crate::report::Section, detail: bool) {
        use crate::report::{bytes, grouped};
        let s = &self.cp.stats;
        section.row("jars opened").count(s.jars_opened).time(s.open_time);
        let cached = if s.files_cached > 0 { format!(", {} from the jar cache", grouped(s.files_cached as u64)) } else { String::new() };
        section.row("files read").count(s.files_inflated).time(s.inflate_time).note(format!("{}{}", bytes(s.bytes_inflated as u64), cached));
        if s.caches_written > 0 {
            section.row("jar caches written").count(s.caches_written).time(s.cache_write_time).note(bytes(s.cache_bytes_written as u64));
        }
        section.row("classes completed").count(self.classes_completed);
        section.row("signatures decoded").count(self.signatures_decoded);
        if s.scan_time > std::time::Duration::ZERO {
            section.row("files read for reflection").count(s.files_scanned).time(s.scan_time);
        }
        if s.class_files_parsed > 0 {
            section.row("class files parsed").count(s.class_files_parsed).time(s.class_parse_time).note(bytes(s.class_bytes as u64));
        }
        if !self.blocked_met.is_empty() {
            let total: u32 = self.blocked_met.iter().map(|(_, n)| n).sum();
            section.row("blocked shapes met").count(total as usize).note(format!("{} distinct", self.blocked_met.len()));
        }
        if detail {
            for f in self.files.as_slice() {
                section.detail(format!("{} ({} bytes)", self.cp.entry_name(f.cp), f.tasty.bytes.len()));
            }
            let mut blocked = self.blocked_met.clone();
            blocked.sort_by(|a, b| b.1.cmp(&a.1).then(a.0.cmp(&b.0)));
            for (d, n) in blocked {
                section.detail(format!("{:>4}  {}", n, d));
            }
        }
    }

    fn report_bodies(&self, report: &mut crate::report::Report, detail: bool) {
        if self.bodies.classes_converted > 0 || !self.bodies.refused.is_empty() {
            let section = report.section("library bodies");
            section.row("classes converted").count(self.bodies.classes_converted);
            section.row("methods typed").count(self.bodies.members_typed).time(self.bodies.time);
            section.row("refused").count(self.bodies.refused.len());
            section.row("members missing").count(self.bodies.misses.len());
            if detail {
                for (what, why) in &self.bodies.refused {
                    section.detail(format!("refused {}: {}", what, why));
                }
                for what in &self.bodies.name_clashes {
                    section.detail(format!("name clash {}", what));
                }
                let mut misses = self.bodies.misses.clone();
                misses.sort_by(|a, b| b.1.cmp(&a.1).then(a.0.cmp(&b.0)));
                for (d, n) in misses {
                    section.detail(format!("{:>4}  {}", n, d));
                }
            }
        }
        if !self.bodies.shapes.is_empty() {
            let (lacking, other): (usize, usize) = self.bodies.shapes.iter().fold((0, 0), |(l, o), g| (l + g.lacking.len(), o + g.other_shape.len()));
            let section = report.section("shape census");
            section.row("std classes standing for jar classes").count(self.bodies.shapes.len());
            section.row("members lacking").count(lacking);
            section.row("members with another shape").count(other);
            for g in &self.bodies.shapes {
                section.detail(format!("{} <- {}: {} members, {} lacking, {} with another shape", g.std, g.jar, g.members, g.lacking.len(), g.other_shape.len()));
                if !g.lacking.is_empty() {
                    section.detail(format!("  lacking: {}", g.lacking.join(", ")));
                }
                if !g.other_shape.is_empty() {
                    section.detail(format!("  other shape: {}", g.other_shape.join(", ")));
                }
            }
        }
    }
}

/// A synthetic val `$N` of a class: what holds the value of a tuple pattern in the body.
fn is_pattern_field(tasty: &TastyFile, e: &Entry) -> bool {
    e.tag == tags::VALDEF && is_pattern_field_name(Some(&tasty.name(e.name)))
}

/// Whether teq supplies a loaded class's synthetic member of the name itself, as it does for a
/// class of the build, where scalac's pickle holds a definition of it: a case class's product
/// members, `copy` and its default getters (the typer's `apply_copy`, the backends' product
/// helpers), a companion's `unapply`, `unapplySeq` and `fromProduct` (the patterns go by the case
/// accessors, the mirrors are derived), an enum's lookup methods (`DesugarEnums.enumLookupMethods`
/// as the typer's builtins answer them) and an object's `writeReplace`; a derived name (a default
/// getter's) is told by its kind.
fn supplied_synthetic(name: &str) -> bool {
    matches!(
        name,
        "equals" | "hashCode" | "toString" | "canEqual" | "productArity" | "productPrefix" | "productElement" | "productElementName" | "copy"
            | "unapply" | "unapplySeq" | "fromProduct" | "ordinal" | "values" | "valueOf" | "fromOrdinal" | "$values" | "$new" | "writeReplace"
    )
}

pub(super) fn is_pattern_field_name(name: Option<&str>) -> bool {
    name.map_or(false, |n| n.len() > 1 && n.starts_with('$') && n[1..].bytes().all(|b| b.is_ascii_digit()))
}

/// The modifiers of an entry: its flags', and `DEPRECATED` where it is annotated so.
fn entry_mods(e: &Entry) -> Mods {
    if e.deprecated {
        crate::typer::deprecation::note_deprecated();
        flag_mods(e.flags) | mods::DEPRECATED
    } else {
        flag_mods(e.flags)
    }
}

pub(super) fn flag_mods(f: Flags) -> Mods {
    let mut m = 0;
    for (tag, bit) in [
        (tags::PRIVATE, mods::PRIVATE),
        (tags::PROTECTED, mods::PROTECTED),
        (tags::SEALED, mods::SEALED),
        (tags::ABSTRACT, mods::ABSTRACT),
        (tags::FINAL, mods::FINAL),
        (tags::CASE, mods::CASE),
        (tags::LAZY, mods::LAZY),
        (tags::OVERRIDE, mods::OVERRIDE),
        (tags::OPAQUE, mods::OPAQUE),
        (tags::INLINE, mods::INLINE),
        (tags::TRANSPARENT, mods::TRANSPARENT),
        (tags::OPEN, mods::OPEN),
        (tags::INFIX, mods::INFIX),
        (tags::MUTABLE, mods::MUTABLE),
        (tags::IMPLICIT, mods::IMPLICIT),
        (tags::GIVEN, mods::GIVEN),
        (tags::ENUM, mods::ENUM),
        (tags::EXTENSION, mods::EXTENSION),
    ] {
        if f.has(tag) {
            m |= bit;
        }
    }
    m
}

pub(super) fn is_using_clause(ps: &[crate::tasty::tree::Param]) -> bool {
    ps.first().map_or(false, |p| p.flags.has(tags::GIVEN) || p.flags.has(tags::IMPLICIT))
}

/// A Scala 2 `(implicit ...)` clause, whose arguments may also be passed without `using`.
fn is_implicit_clause(ps: &[crate::tasty::tree::Param]) -> bool {
    ps.first().map_or(false, |p| p.flags.has(tags::IMPLICIT) && !p.flags.has(tags::GIVEN))
}

/// The class an object entry is the companion of, if its outer declares one.
#[derive(Clone, Copy, PartialEq, Eq)]
enum Companion {
    OfClass,
    OfEnum,
}

impl<'a> Worker<'a> {
    /// Sets the classpath up: every package of the jars gets its id, so that imports and
    /// qualified names resolve before anything is read.
    pub fn set_classpath(&mut self, cp: Classpath, jar_files: Vec<FileId>, jdk_file: FileId, release: Option<u32>, std: crate::StdMode) {
        let mut loaded = Loaded::new(cp, jar_files, jdk_file, release);
        let scala_library = std == crate::StdMode::ScalaLibrary;
        loaded.scala_library = scala_library;
        let n = loaded.cp.packages.len();
        for i in 0..n {
            let path = loaded.cp.packages[i].path.clone();
            let mut p = ROOT_PKG;
            for seg in path.split('/').filter(|s| !s.is_empty()) {
                let name = self.interner.intern(&package_segment(seg));
                p = self.syms.sub_pkg(self.interner, p, name);
            }
            if loaded.pkg_slots.len() <= p.idx() {
                loaded.pkg_slots.resize(p.idx() + 1, NONE);
            }
            loaded.pkg_slots[p.idx()] = i as u32;
            let mut objects: Vec<CpFile> = Vec::new();
            for &f in &loaded.cp.packages[i].files {
                let stem = loaded.cp.stem(f);
                if (stem == "package" || stem.ends_with("$package")) && !objects.iter().any(|&o| loaded.cp.stem(o) == stem) {
                    objects.push(f);
                }
            }
            // A Scala 2 `package.class` is the package's object `package` where no TASTy file of the name stands
            // before it on the class path, whose first entry of a name is the one dotty lists
            // (`AggregateClassPath.list`).
            if let Some(&f) = loaded.cp.packages[i].scala2_objects.first() {
                match objects.iter().position(|&o| loaded.cp.stem(o) == "package") {
                    None => objects.push(f),
                    Some(k) if f.jar < objects[k].jar => objects[k] = f,
                    Some(_) => {}
                }
            }
            loaded.pkg_states[i].package_objects = objects;
        }
        self.loaded = Some(std::sync::Arc::new(LoadedCell(std::cell::UnsafeCell::new(loaded))));
        let predef = self.interner.intern("Predef");
        let scala = self.b.scala_pkg;
        if let Some(super::resolve::TermRef::Global(s)) = self.pkg_term(scala, predef) {
            if let SymKind::Object(c) = self.syms.sym(s).kind {
                self.loaded_mut().predef = Some(c);
            }
        }
    }

    // ---- packages ----

    /// Every top-level class and object the class path holds, by package (dotted), name and
    /// whether it is an object, the JDK's once it is open: completion's catalogue.
    pub(crate) fn class_path_names(&self) -> Vec<(String, String, bool)> {
        let Some(loaded) = self.loaded.as_ref() else { return Vec::new() };
        let mut out = Vec::new();
        for pkg in &loaded.cp.packages {
            if pkg.path.is_empty() {
                continue;
            }
            let owner = pkg.path.replace('/', ".");
            for &f in pkg.files.iter().chain(&pkg.classes) {
                let stem = loaded.cp.stem(f);
                let object = stem.ends_with('$');
                let stem = stem.strip_suffix('$').unwrap_or(stem);
                if stem.is_empty() || stem.contains('$') || stem == "package" || stem == "module-info" || stem == "package-info" {
                    continue;
                }
                out.push((owner.clone(), stem.to_string(), object));
            }
        }
        out.extend(self.jdk_names().into_iter().map(|(owner, name)| (owner, name, false)));
        out
    }

    /// The top-level classes and objects the class path holds in package `p`, by the names of
    /// its jars' and directories' entries, the JDK's once it is open: what a completion offers of
    /// a package before a lookup enters it (`typer::complete`). Nested classes, package objects
    /// and names the compiler encoded are left out.
    pub(crate) fn catalogue_names(&self, p: PkgId) -> Vec<String> {
        let Some(loaded) = self.loaded.as_ref() else { return Vec::new() };
        let mut out: Vec<String> = Vec::new();
        if let Some(slot) = loaded.slot(p) {
            let pkg = &loaded.cp.packages[slot];
            for &f in pkg.files.iter().chain(&pkg.classes) {
                let stem = loaded.cp.stem(f);
                let stem = stem.strip_suffix('$').unwrap_or(stem);
                if stem.is_empty() || stem.contains('$') || stem == "package" || stem == "module-info" || stem == "package-info" {
                    continue;
                }
                out.push(stem.to_string());
            }
        }
        out.extend(self.jdk_class_names(p));
        out.sort();
        out.dedup();
        out
    }

    /// Enters what the jars hold under `name` in package `p`, if anything, so that the
    /// package's entries answer the lookup that missed.
    #[cold]
    #[inline(never)]
    pub(super) fn load_pkg_member(&mut self, p: PkgId, name: Name) -> bool {
        self.load_pkg_member_with_java(p, name, true)
    }

    pub(super) fn load_pkg_member_with_java(&mut self, p: PkgId, name: Name, read_java: bool) -> bool {
        if self.forked && self.pkg_member_settled(p, name) {
            crate::measure::looked_up_unlocked(crate::measure::Lookup::JarMember);
            return false;
        }
        self.with_loader_for(crate::measure::Hold::JarLookup, |w| {
            let entered = w.load_pkg_member_unlocked(p, name, read_java);
            crate::measure::looked_up(crate::measure::Lookup::JarMember, entered);
            entered
        })
    }

    /// Whether `load_pkg_member` would enter nothing for `name` in `p`, read outside the
    /// loader's lock: the package's name indexes are built and the
    /// class file of the name, if any, and the package's objects are entered and published, so
    /// that the package's entries a caller reads again are the loader's; a Scala 2 or a Java
    /// class of the name in the jars is entered, or there is none, and the package is no JDK
    /// one, whose index is the lock holder's. Any other answer is the lock's to give, with the
    /// same checks made again under it.
    fn pkg_member_settled(&mut self, p: PkgId, name: Name) -> bool {
        if crate::shared::lock_depth() > 0 {
            return false;
        }
        let Some(loaded) = self.loaded.as_ref() else { return true };
        let slot = loaded.slot(p);
        if slot.is_some_and(|slot| !self.jar_member_settled(slot, name)) {
            return false;
        }
        self.java_pkg_member_settled(p, name, slot)
    }

    /// The jars' part of `pkg_member_settled`, for the package at `slot`.
    fn jar_member_settled(&self, slot: usize, name: Name) -> bool {
        let loaded = self.loaded.as_ref().unwrap();
        let state = &loaded.pkg_states[slot];
        let encoded = encode_name(self.interner.get(name));
        let Some(names) = state.names.get() else { return false };
        if names.get(&*encoded).is_some_and(|f| !loaded.files_done.contains_key(f)) {
            return false;
        }
        if !state.objects_done.load(std::sync::atomic::Ordering::Acquire) {
            return false;
        }
        let std_file = self.source(self.env.file).is_std && !loaded.is_jar(self.env.file);
        if self.jvm && loaded.cp.holds_scala2() && !std_file {
            let Some(java) = state.java_names.get() else { return false };
            if java.get(&*encoded).is_some_and(|&f| loaded.cp.is_scala2(f) && !loaded.files_done.contains_key(&f)) {
                return false;
            }
        }
        true
    }

    pub(super) fn load_pkg_member_unlocked(&mut self, p: PkgId, name: Name, read_java: bool) -> bool {
        if let Some(slot) = self.loaded.as_ref().and_then(|l| l.slot(p)) {
            if let Some(f) = self.class_file_named(slot, name) {
                if !self.file_entered(f) {
                    if super::prep::capturing() {
                        self.prep_note_pkg_member(p, name);
                    }
                    self.enter_file(f, p);
                    // A package object's alias may share the name of a class file's object
                    // (`zio.Trace`); both are the package's members from then on.
                    self.enter_pkg_objects(p);
                    return true;
                }
            }
        }
        let objects = self.enter_pkg_objects(p);
        let defined = self.syms.has_named(self.interner, p, name);
        if objects && defined {
            return true;
        }
        if self.loaded.is_some() && (self.load_scala2_pkg_member(p, name) || (read_java && self.load_java_pkg_member(p, name))) {
            return true;
        }
        objects
    }

    /// Enters the class file of a Scala 2 jar named `name` in package `p` when it holds a
    /// pickle: its top-level class and object.
    fn load_scala2_pkg_member(&mut self, p: PkgId, name: Name) -> bool {
        let loaded = self.loaded.as_ref().unwrap();
        if !self.jvm || !loaded.cp.holds_scala2() || (self.source(self.env.file).is_std && !loaded.is_jar(self.env.file)) {
            return false;
        }
        let Some(slot) = loaded.slot(p) else { return false };
        let encoded = encode_name(self.interner.get(name)).into_owned();
        let Some(f) = self.java_class_file_named(slot, &encoded) else { return false };
        if !self.loaded.as_ref().unwrap().cp.is_scala2(f) || self.file_entered(f) {
            return false;
        }
        let pickled = self.loaded_mut().cp.class_file(f).map_or(false, |cf| cf.scala_sig.is_some());
        if !pickled {
            return false;
        }
        self.enter_file(f, p);
        self.enter_pkg_objects(p);
        true
    }

    /// The Java class file `stem` of the package, when the jars hold one that no TASTy file
    /// accounts for.
    pub(super) fn java_class_file_named(&mut self, slot: usize, stem: &str) -> Option<CpFile> {
        self.with_loader_for(crate::measure::Hold::JarEntry, |w| {
            let found = w.java_class_file_named_unlocked(slot, stem);
            crate::measure::looked_up(crate::measure::Lookup::JavaClassFile, found.is_some());
            found
        })
    }

    pub(super) fn java_class_file_named_unlocked(&mut self, slot: usize, stem: &str) -> Option<CpFile> {
        let loaded = self.loaded.as_ref().unwrap();
        let tasty = loaded.pkg_names(slot);
        let java = loaded.pkg_states[slot].java_names.get_or_init(|| {
            let mut names = FxMap::default();
            for &f in &loaded.cp.packages[slot].classes {
                if !loaded.cp.is_scala(tasty, f) {
                    names.entry(loaded.cp.stem(f).into()).or_insert(f);
                }
            }
            names
        });
        java.get(stem).copied()
    }

    /// Enters the package objects of `p` from the jars, once; whether this was the first time.
    pub(super) fn enter_pkg_objects(&mut self, p: PkgId) -> bool {
        self.with_loader_for(crate::measure::Hold::JarEntry, |w| {
            let entered = w.enter_pkg_objects_unlocked(p);
            crate::measure::looked_up(crate::measure::Lookup::PackageObjects, entered);
            entered
        })
    }

    pub(super) fn enter_pkg_objects_unlocked(&mut self, p: PkgId) -> bool {
        let Some(slot) = self.loaded.as_ref().and_then(|l| l.slot(p)) else { return false };
        let loaded = self.loaded_mut();
        if loaded.pkg_states[slot].objects_entered {
            return false;
        }
        loaded.pkg_states[slot].objects_entered = true;
        let objects = loaded.pkg_states[slot].package_objects.clone();
        // Every object is entered before a name of the package is selected among them
        // (`spill_package_objects`), so that the selection reads the whole set.
        for f in objects {
            if self.jvm || !self.loaded.as_ref().unwrap().cp.is_scala2(f) {
                self.enter_package_object(f, p);
            }
        }
        self.spill_package_objects(p);
        self.loader_done(super::LoaderDone::Objects(slot));
        true
    }

    fn class_file_named(&mut self, slot: usize, name: Name) -> Option<CpFile> {
        let encoded = encode_name(self.interner.get(name));
        self.loaded.as_ref().unwrap().pkg_names(slot).get(&*encoded).copied()
    }

    fn file_entered(&self, f: CpFile) -> bool {
        self.loaded.as_ref().unwrap().file_index.contains_key(&f)
    }

    pub(super) fn open_file(&mut self, f: CpFile) -> Option<u32> {
        if let Some(&i) = self.loaded.as_ref().unwrap().file_index.get(&f) {
            return Some(i);
        }
        let p = self.phase(super::profile::Phase::TastyRead);
        let read = self.loaded_mut().cp.file(f);
        self.phase_end(p);
        let file_id = self.loaded.as_ref().unwrap().jar_files[f.jar as usize];
        let tasty = match read {
            Ok(t) => t,
            Err(e) => {
                self.diags.error(file_id, Span::default(), e);
                return None;
            }
        };
        // The record is whole before it is pushed: a worker outside the lock may read it as soon
        // as an index of it reaches that worker.
        let provenance = self.read_provenance(&tasty, f, file_id);
        let loaded = self.loaded_mut();
        let i = loaded.files.len() as u32;
        loaded.files.push(LoadedFile { tasty, cp: f, file_id, provenance });
        loaded.tables.push(FileTables::default());
        loaded.file_index.insert(f, i);
        Some(i)
    }

    /// Enters the top-level definitions of a class file into its package.
    fn enter_file(&mut self, f: CpFile, pkg: PkgId) -> Option<u32> {
        let file = self.open_file(f)?;
        let tasty = self.tasty(file);
        let tops = crate::tasty::tree::index_top_level(&tasty);
        let entries: Vec<Entry> = tops.into_iter().map(|t| t.entry).collect();
        self.enter_entries(file, &entries, Owner::Package(pkg));
        self.loader_done(super::LoaderDone::File(f));
        Some(file)
    }

    /// Enters a package object and records it with the file it was read from among the
    /// package's objects (`PkgInfo::package_objects`): what stands in `object package` or
    /// `object file$package` is what the package defines, its members spilled into the package's
    /// entries once every object of the package is entered (`spill_package_objects`).
    fn enter_package_object(&mut self, f: CpFile, pkg: PkgId) {
        let Some(file) = self.enter_file(f, pkg) else { return };
        let stem = self.loaded.as_ref().unwrap().cp.stem(f).to_string();
        // The file's object is the one whose name, encoded, is the file's, as a class file is named by its class's
        // name encoded (`class_file_named`): `a$minusb$package.tasty` holds `a-b$package` (of `a-b.scala`) or
        // `a$minusb$package` (of `a$minusb.scala`), and scalac's separate compilation reads the members of both.
        let Some(obj) = self.file_tables(file).classes.values().copied().find(|&c| {
            let info = self.syms.class(c);
            info.kind == ClassKind::Object && info.owner == Owner::Package(pkg) && encode_name(self.interner.get(info.name)) == stem.as_str()
        }) else {
            return;
        };
        self.complete_class(obj);
        // The program's own `package object` stays the package's object `package`: its members
        // are the current run's, which dotty's `dropStale` keeps alone.
        let source_object = self.syms.pkg(pkg).package_object.is_some_and(|o| self.program_source(self.syms.class(o).file));
        if stem == "package" && !source_object {
            self.syms.pkgs[pkg.idx()].package_object = Some(obj);
        }
        let associated = Arc::new(self.loaded.as_ref().unwrap().cp.associated_file(f));
        let rank = (stem != "package", f.jar, f.entry);
        self.syms.pkgs[pkg.idx()].package_objects.push(PackageObject { class: obj, file: associated, rank });
        let info = self.syms.class(obj);
        let members: Vec<SymId> = info.member_order.clone();
        let nested: Vec<Name> = info.nested.keys().copied().collect();
        let aliases: Vec<Name> = info.type_aliases.keys().copied().collect();
        let extensions = info.extensions.clone();
        // What the std defines under a name the object spills is the binding: its file enters
        // first, so that the package's entry is the std's.
        for &n in nested.iter().chain(&aliases) {
            self.demand_std(pkg, n, crate::stdindex::TYPE);
        }
        for &s in &members {
            let n = self.syms.sym(s).name;
            self.demand_std(pkg, n, crate::stdindex::TERM | crate::stdindex::TYPE);
        }
        // Where a product's bodies are converted, its file's top-level definitions are the
        // package's, as the whole program has them: called by their paths, typed and emitted as
        // the top level of a pseudo file of their own (`Worker::check_product_package`).
        let product = self.loaded.as_ref().unwrap().cp.is_products(f);
        if product && !self.jvm && !self.writes_products && stem.ends_with("$package") {
            let mut defs: Vec<SymId> = Vec::new();
            for &m in self.syms.class(obj).members.values() {
                match self.syms.alternatives(m) {
                    Some(alts) => defs.extend(alts.iter().copied()),
                    None => defs.push(m),
                }
            }
            defs.extend(extensions);
            defs.extend(self.syms.class(obj).givens.iter().copied());
            let mut classes: Vec<ClassId> = Vec::new();
            for s in defs {
                if self.syms.sym(s).owner == Owner::Class(obj) {
                    self.syms.sym_mut(s).owner = Owner::Package(pkg);
                    self.loaded_mut().product_package_members.insert(s, obj);
                    classes.extend(self.syms.sym(s).impl_class);
                }
            }
            // The classes the object holds, a given's class among them, are the package's too.
            classes.extend(self.syms.class(obj).nested.values().copied());
            classes.retain(|&k| self.syms.class(k).owner == Owner::Class(obj));
            classes.sort();
            classes.dedup();
            for k in classes {
                self.syms.class_mut(k).owner = Owner::Package(pkg);
                self.loaded_mut().product_package_classes.insert(k, obj);
            }
            self.loaded_mut().product_packages.insert(obj, false);
            // The object is its file's module of those definitions, as the namer's of a source's
            // (`Worker::file_module`): what reflection and the writer read them through.
            let file = self.syms.class(obj).file;
            self.file_modules.insert((file.0, pkg.0), obj);
        }
    }

    /// Gives a builtin class of package `scala` (a tuple or function class) the members and
    /// base types of the library's class of that name: the builtin stays the type, and meets
    /// what the library declares for it.
    pub(super) fn link_library_class(&mut self, c: ClassId) {
        let (name, pkg) = match self.syms.class(c).owner {
            Owner::Package(p) => (self.syms.class(c).name, p),
            _ => return,
        };
        let Some(slot) = self.loaded.as_ref().and_then(|l| l.slot(pkg)) else { return };
        let Some(f) = self.class_file_named(slot, name) else { return };
        if self.file_entered(f) {
            return;
        }
        self.loaded_mut().entering_shadowed = true;
        self.enter_file(f, pkg);
        self.loaded_mut().entering_shadowed = false;
        let Some(lib) = self.loaded.as_ref().unwrap().shadowed.get(&(pkg, name)).copied() else { return };
        self.loaded_mut().builtin_of.insert(lib, c);
        self.complete_class(lib);
        // A member the std defines as an extension on the builtin (`andThen`, `swap`,
        // `length`) is the std's: the builtin's value has no such method.
        let scala = self.b.scala_pkg;
        let shadowed: Vec<Name> = self.syms.extension_names(scala).collect();
        for n in shadowed {
            self.syms.class_mut(lib).members.remove(&n);
        }
        let own: Vec<TParamId> = self.syms.class(c).tparams.clone();
        let theirs: Vec<TParamId> = self.syms.class(lib).tparams.clone();
        if own.len() != theirs.len() {
            return;
        }
        let subst: Subst = theirs.iter().zip(&own).map(|(&t, &o)| (t, self.types.param(o))).collect();
        let inherited: Vec<(ClassId, TypeId)> = self.syms.class(lib).base_types.clone();
        let mut bases = self.syms.class(c).base_types.clone();
        for (b, bt) in inherited {
            let t = self.types.subst(bt, &subst);
            if !bases.iter().any(|&(x, _)| x == b) {
                bases.push((b, t));
            }
        }
        // The builtin, complete before, meets more bases (`base_type_cache`).
        self.clear_base_caches();
        self.syms.class_mut(c).base_types = bases;
        self.syms.class_mut(c).rule_prefix = 0;
        if self.syms.class(c).base_types.len() > 1 {
            self.mark_members_meeting_inherited(c);
            // A val of the builtin implementing a def the library declares for it (a tuple's
            // `_1`, `ProductN`'s, which `productElement` reads) is a getter, as dotty's `Getters`
            // makes every val of a class: `mark_accessors`, which the builtin's check, with no
            // definition and before these bases, did not run.
            self.mark_accessors(c);
        }
    }

    /// The key of the pseudo file a definition of a jar is converted into: its TASTy file and
    /// the address of the definition there (`zio-json.jar!zio/json/JsonDecoder.tasty@<address>`).
    pub(super) fn body_key(&self, file: u32, addr: Addr) -> String {
        let loaded = self.loaded.as_ref().unwrap();
        let f = loaded.file(file);
        format!("{}!{}@{}", self.source(f.file_id).key, loaded.cp.entry_name(f.cp), addr)
    }

    pub(super) fn tasty(&self, file: u32) -> Arc<TastyFile> {
        self.loaded.as_ref().unwrap().file(file).tasty.clone()
    }

    /// What the loader entered of the loaded file `file` (`FileTables`): the lock holder's, read
    /// under the loader's lock or with one worker.
    pub(super) fn file_tables(&self, file: u32) -> &FileTables {
        debug_assert!(!self.forked || crate::shared::lock_depth() > 0, "the tables of loaded file {} read outside the loader's lock", file);
        &self.loaded.as_ref().unwrap().tables[file as usize]
    }

    pub(super) fn lname(&mut self, tasty: &TastyFile, n: u32) -> Name {
        if let Some(&id) = tasty.interned.borrow().get(n as usize).filter(|&&id| id != u32::MAX) {
            return Name(id);
        }
        let name = self.tasty_name(tasty, tasty.source_name(n));
        if let Some(slot) = tasty.interned.borrow_mut().get_mut(n as usize) {
            *slot = name.0;
        }
        name
    }

    /// A TASTy name as teq names it: `TastyUnpickler.readNameContents`' `UNIQUE` read back as its kind's derived name
    /// (`uniqueNameKindOfSeparator(separator)(original, num)`) for the kinds teq derives (`ContextBoundParamName`'s
    /// `evidence$`, `WildcardParamName`'s `_$`, of no underlying name) and `SUPERACCESSOR` read by kind.
    pub(super) fn tasty_name(&self, tasty: &TastyFile, n: u32) -> Name {
        if matches!(tasty.names.get(n as usize), Some(crate::tasty::TName::SuperAccessor(_))) {
            return self.interner.super_accessor(&tasty.name(n));
        }
        if let Some(crate::tasty::TName::Unique { separator, num, underlying: None }) = tasty.names.get(n as usize) {
            match tasty.simple(*separator) {
                Some("evidence$") => return self.interner.unique("evidence$", *num),
                Some("_$") => return self.interner.unique("_$", *num),
                _ => {}
            }
        }
        self.interner.intern(&tasty.name(n))
    }

    // ---- entering classes ----

    /// Enters classes, objects, aliases and opaque types among `entries` under `owner`; vals
    /// and defs are entered when their class completes. Module vals come after the classes so
    /// that their modifiers find the object.
    fn enter_entries(&mut self, file: u32, entries: &[Entry], owner: Owner) {
        let tasty = self.tasty(file);
        let class_names: Vec<(Name, bool)> = entries
            .iter()
            .filter(|e| e.tag == tags::TYPEDEF && e.is_class && !tasty.is_object_class(e.name))
            .map(|e| (self.lname(&tasty, e.name), e.flags.has(tags::ENUM)))
            .collect();
        // The case classes, an enum's class cases among them, whose synthesized companions are the
        // ones the program's own have (`Desugar.classDef`, `enter_enum_case_companion`).
        let case_names: Vec<Name> = entries
            .iter()
            .filter(|e| e.tag == tags::TYPEDEF && e.is_class && !tasty.is_object_class(e.name) && e.flags.has(tags::CASE))
            .map(|e| self.lname(&tasty, e.name))
            .collect();
        let product = self.loaded.as_ref().map_or(false, |l| l.cp.is_products(l.file(file).cp));
        // A given with a body and no parameters is a given object in scalac's pickle; in teq's
        // model, which another module's classes are read as, a lazy given of a class of its own.
        let given_objects: Vec<Name> = if product {
            entries
                .iter()
                .filter(|e| e.tag == tags::VALDEF && e.flags.has(tags::OBJECT) && e.flags.has(tags::GIVEN))
                .map(|e| self.lname(&tasty, e.name))
                .collect()
        } else {
            Vec::new()
        };
        for e in entries {
            if e.tag == tags::TYPEDEF {
                if e.is_class && tasty.is_object_class(e.name) && !given_objects.is_empty() {
                    let name = self.lname(&tasty, e.name);
                    if given_objects.contains(&name) {
                        self.enter_product_given_object(file, e, owner, name);
                        continue;
                    }
                }
                if e.is_class {
                    let companion = if tasty.is_object_class(e.name) {
                        let name = self.lname(&tasty, e.name);
                        class_names.iter().find(|(n, _)| *n == name).map(|&(_, is_enum)| if is_enum { Companion::OfEnum } else { Companion::OfClass })
                    } else {
                        None
                    };
                    let entered = self.enter_loaded_class(file, e, owner, companion);
                    // The companion a case class's pickle has synthesized (`Desugar.classDef`).
                    if let Some(c) = entered.filter(|_| e.flags.has(tags::SYNTHETIC) && tasty.is_object_class(e.name)) {
                        if case_names.contains(&self.lname(&tasty, e.name)) {
                            self.syms.class_mut(c).made_companion = true;
                        }
                    }
                } else {
                    self.enter_loaded_type(file, e, owner);
                }
            }
        }
        for e in entries {
            if e.tag == tags::VALDEF && e.flags.has(tags::OBJECT) {
                let name = self.lname(&tasty, e.name);
                if given_objects.contains(&name) {
                    let sym = match owner {
                        Owner::Package(p) => self.syms.scoped(self.interner, p, name).and_then(|x| x.term),
                        Owner::Class(c) => self.syms.class(c).members.get(&name).copied(),
                        Owner::Local => None,
                    };
                    if let Some(sym) = sym {
                        self.loaded_mut().tables[file as usize].terms.insert(e.addr, sym);
                    }
                    continue;
                }
                self.note_module_val(file, e, owner);
            }
        }
    }

    /// A given object of another module's products as teq models the program's own: a lazy
    /// given whose value is the one instance of a class of its own (`SymInfo::impl_class`).
    fn enter_product_given_object(&mut self, file: u32, e: &Entry, owner: Owner, name: Name) {
        let file_id = self.loaded.as_ref().unwrap().file(file).file_id;
        let cid = self.syms.new_class(name, ClassKind::GivenImpl, mods::FINAL, owner, file_id, None, Span::default());
        self.loaded_mut().classes.insert(cid, LClass { file, addr: e.addr, value_case: false });
        self.loaded_mut().tables[file as usize].classes.insert(e.addr, cid);
        let sym = self.syms.new_sym(name, SymKind::Given, mods::FINAL | mods::LAZY | mods::GIVEN, owner, file_id, None, Span::default());
        // Its type is the type it was declared with, the class's one parent past `Object`, as the program's own
        // given has; of several parents (`given A, B:`, `given t: P() with Q`) their intersection (check.rs's given
        // signature). In a compilation with a file at 3.6 or 3.7-migration (`compilation_unported`) the class's last
        // parent, as teq read it before.
        let tasty = self.tasty(file);
        let sig = Decoder::new(&tasty).class_sig(e.addr);
        let mut cx = MapCx::new(file);
        let ty = if self.compilation_unported {
            match sig.parents.last() {
                Some(p) => self.map_type(&mut cx, p),
                None => self.types.class(cid, &[]),
            }
        } else {
            let parents: Vec<TypeId> = sig.parents.iter().map(|p| self.map_type(&mut cx, p)).collect();
            let declared: Vec<TypeId> = parents.iter().copied().filter(|&t| t != self.b.t_any_ref).collect();
            match declared[..] {
                [] => parents.last().copied().unwrap_or_else(|| self.types.class(cid, &[])),
                [one] => one,
                _ => declared.iter().copied().reduce(|x, y| self.types.inter(x, y)).unwrap_or(declared[0]),
            }
        };
        {
            let mut s = self.syms.sym_mut(sym);
            s.sig = Some(Arc::new(MethodSig::value(ty)));
            s.state().set(Completion::Done);
            s.impl_class = Some(cid);
        }
        self.register_term(owner, sym);
        match owner {
            Owner::Package(p) => self.syms.pkgs[p.idx()].givens.push(sym),
            Owner::Class(c) => self.syms.class_mut(c).givens.push(sym),
            Owner::Local => {}
        }
        let tasty = self.tasty(file);
        let mut decoder = Decoder::new(&tasty);
        let nested = decoder.nested_types(e.addr);
        self.enter_entries(file, &nested, Owner::Class(cid));
    }

    fn enter_loaded_class(&mut self, file: u32, e: &Entry, owner: Owner, companion: Option<Companion>) -> Option<ClassId> {
        let companion_class = companion.is_some();
        let tasty = self.tasty(file);
        let is_object = tasty.is_object_class(e.name);
        let name = self.lname(&tasty, e.name);
        let file_id = self.loaded.as_ref().unwrap().file(file).file_id;
        let mut m = entry_mods(e);
        // An object nested in a trait or class, a companion too, an enum's as well, is an inner
        // class whose instance the outer holds in a val of the object's name
        // (`ClassInfo::inner_object`); one with a companion class is not among the outer's
        // nested classes, where the companion stands under that name.
        let inner_object = is_object && matches!(owner, Owner::Class(o) if !matches!(self.syms.class(o).kind, ClassKind::Object | ClassKind::Builtin));
        let is_object = is_object && !inner_object;
        let product = self.loaded.as_ref().map_or(false, |l| l.cp.is_products(l.file(file).cp));
        let kind = if is_object {
            ClassKind::Object
        } else if product && e.flags.has(tags::SYNTHETIC) && e.flags.has(tags::GIVEN) {
            // The class of a given with a body and parameters, as teq models the program's.
            ClassKind::GivenImpl
        } else if e.flags.has(tags::TRAIT) {
            ClassKind::Trait
        } else if e.flags.has(tags::ENUM) && !e.flags.has(tags::CASE) {
            ClassKind::Enum
        } else if e.flags.has(tags::ENUM) && e.flags.has(tags::CASE) {
            ClassKind::EnumCase
        } else {
            ClassKind::Class
        };
        // An object a package object spills (`scala.Tuple$package.EmptyTuple`) is the std's
        // top-level object of that name where the std defines one, in the file's own
        // references too.
        if is_object {
            if let Some(obj) = self.std_object_spilled(owner, name) {
                self.loaded_mut().tables[file as usize].classes.insert(e.addr, obj);
                return None;
            }
        }
        // A name the program or the std defines itself shadows the library's.
        let taken = match owner {
            Owner::Package(p) => {
                self.demand_std(p, name, crate::stdindex::TYPE | crate::stdindex::TERM);
                let entry = self.syms.entry_named(self.interner, p, name);
                if is_object {
                    entry.and_then(|e| e.term).is_some()
                } else {
                    entry.map_or(false, |e| e.class.is_some() || e.alias.is_some())
                }
            }
            Owner::Class(c) => {
                if is_object || inner_object {
                    self.syms.class(c).members.contains_key(&name)
                } else {
                    self.syms.class(c).nested.contains_key(&name)
                }
            }
            Owner::Local => true,
        };
        let shadowed = taken && !is_object && self.loaded.as_ref().unwrap().entering_shadowed && matches!(owner, Owner::Package(_));
        if taken && !shadowed {
            // The file's own references to a class a builtin stands for mean the builtin.
            if let Owner::Package(p) = owner {
                if let Some(b) = self.syms.scoped(self.interner, p, name).and_then(|e| e.class).filter(|&b| self.syms.class(b).kind == ClassKind::Builtin) {
                    self.loaded_mut().tables[file as usize].classes.insert(e.addr, b);
                }
            }
            return None;
        }
        if is_object || inner_object {
            m |= mods::FINAL;
        }
        // The class of an inner companion object goes by scalac's module class name, apart
        // from its companion's.
        let class_name = if inner_object && companion_class { self.interner.intern(&format!("{}$", self.name_ref(name))) } else { name };
        let cid = self.syms.new_class(class_name, kind, m, owner, file_id, None, Span::default());
        self.mark_inner_class(cid);
        if inner_object {
            let sym = self.syms.new_sym(name, SymKind::Val, mods::FINAL | mods::LAZY, owner, file_id, None, Span::default());
            let ty = self.types.class(cid, &[]);
            let mut s = self.syms.sym_mut(sym);
            s.sig = Some(Arc::new(MethodSig::value(ty)));
            s.state().set(Completion::Done);
            self.register_term(owner, sym);
            self.syms.class_mut(cid).inner_object = Some(sym);
            // An enum's companion holds its cases, as the program's own does.
            if let (Some(Companion::OfEnum), Some(en)) = (companion, self.existing_class(owner, name)) {
                self.syms.class_mut(en).companion = Some(cid);
                self.syms.class_mut(cid).companion = Some(en);
            }
        }
        // The library's tuple cons is the one the tuple rules relate to `TupleN` where the
        // standard library does not supply it.
        if self.b.cons_tuple.is_none() && matches!(owner, Owner::Package(p) if p == self.b.scala_pkg) && name == crate::names::CONS_TUPLE {
            self.b.cons_tuple = Some(cid);
            self.types.mark_op_class(cid);
        }
        if shadowed {
            if let Owner::Package(p) = owner {
                self.loaded_mut().shadowed.insert((p, name), cid);
                self.bind_function_interface(p, name, cid);
            }
        }
        self.loaded_mut().classes.insert(cid, LClass { file, addr: e.addr, value_case: false });
        self.loaded_mut().tables[file as usize].classes.insert(e.addr, cid);
        if e.js_annotated {
            self.mark_loaded_js_class(file, e, cid, name);
        }
        if kind == ClassKind::Class && extends_any_val(&tasty, e.addr) {
            self.syms.class_mut(cid).value_class = true;
        }
        if is_object {
            let sym = self.syms.new_sym(name, SymKind::Object(cid), m & !mods::FINAL, owner, file_id, None, Span::default());
            let ty = self.types.class(cid, &[]);
            let mut s = self.syms.sym_mut(sym);
            s.sig = Some(Arc::new(MethodSig::value(ty)));
            s.state().set(Completion::Done);
            self.syms.class_mut(cid).module_sym = Some(sym);
            self.register_term(owner, sym);
            if let Some(class) = self.existing_class(owner, name) {
                self.syms.class_mut(class).companion = Some(cid);
                self.syms.class_mut(cid).companion = Some(class);
            }
        } else if shadowed {
        } else {
            match owner {
                Owner::Package(p) => {
                    self.syms.enter_scoped(self.interner, p, name).class = Some(cid);
                    self.note_runtime_class(p, name, cid);
                }
                Owner::Class(_) if inner_object && companion_class => {}
                Owner::Class(c) => {
                    let mut info = self.syms.class_mut(c);
                    let old = info.nested.insert(name, cid);
                    info.order_nested(old, cid);
                    crate::symbols::type_member_written(name);
                }
                Owner::Local => {}
            }
            if let Some(obj) = self.existing_object(owner, name).filter(|_| !inner_object) {
                self.syms.class_mut(cid).companion = Some(obj);
                self.syms.class_mut(obj).companion = Some(cid);
            }
            // An inner companion object entered after its class: the two are companions, as
            // `Desugar.classDef` makes them members of one class.
            if inner_object && companion_class {
                if let Some(class) = self.existing_class(owner, name) {
                    self.syms.class_mut(cid).companion = Some(class);
                    self.syms.class_mut(class).companion = Some(cid);
                }
            }
            if kind == ClassKind::EnumCase {
                if let Owner::Class(companion) = owner {
                    if let Some(en) = self.syms.class(companion).companion.filter(|&en| self.syms.class(en).kind == ClassKind::Enum) {
                        self.syms.class_mut(en).children.push(cid);
                        if let Some(ordinal) = self.product_case_ordinal(companion, e.addr).or_else(|| self.encoded_case_ordinal(file, e.addr, true)) {
                            self.syms.class_mut(cid).ordinal = ordinal;
                        }
                    }
                }
            }
        }
        let mut decoder = Decoder::new(&tasty);
        let tparams = decoder.class_tparams(e.addr);
        let ids: Vec<TParamId> = tparams
            .iter()
            .map(|tp| {
                let n = self.lname(&tasty, tp.name);
                let id = self.syms.new_tparam(n, variance_of(tp.flags));
                self.syms.tparams[id.idx()].arity = types::hk_arity(&tp.info);
                self.loaded_mut().tables[file as usize].tparams.insert(tp.addr, id);
                id
            })
            .collect();
        self.syms.class_mut(cid).tparams = ids;
        let nested = decoder.nested_types(e.addr);
        self.enter_entries(file, &nested, Owner::Class(cid));
        Some(cid)
    }

    /// A type alias or an opaque type of a class or package object.
    fn enter_loaded_type(&mut self, file: u32, e: &Entry, owner: Owner) {
        let tasty = self.tasty(file);
        let name = self.lname(&tasty, e.name);
        let file_id = self.loaded.as_ref().unwrap().file(file).file_id;
        let taken = match owner {
            Owner::Package(p) => {
                self.demand_std(p, name, crate::stdindex::TYPE);
                self.syms.entry_named(self.interner, p, name).map_or(false, |e| e.class.is_some() || e.alias.is_some())
            }
            // An object's class takes no type name: `final type AggregationFramework =
            // AggregationFramework.type` beside `object AggregationFramework` is a type member,
            // as in scalac, where the module class is `AggregationFramework$`.
            Owner::Class(c) => {
                let info = self.syms.class(c);
                let module_class = |n: ClassId| self.syms.class(n).kind == ClassKind::Object || self.syms.class(n).inner_object.is_some();
                info.nested.get(&name).is_some_and(|&n| !module_class(n)) || info.type_aliases.contains_key(&name)
            }
            Owner::Local => true,
        };
        if taken {
            return;
        }
        let mut decoder = Decoder::new(&tasty);
        let sig = decoder.type_def_sig(e.addr);
        let abstract_member = !e.flags.has(tags::OPAQUE) && matches!(strip_lambda(&sig.rhs), TType::Bounds(..));
        // The operations of `scala.compiletime.ops` are abstract type members the compiler
        // evaluates; they load as the opaque types teq's own std declares them as.
        if e.flags.has(tags::OPAQUE) || (abstract_member && self.is_compiletime_ops_object(owner)) {
            let cid = self.syms.new_class(name, ClassKind::Opaque, flag_mods(e.flags), owner, file_id, None, Span::default());
            if abstract_member {
                self.types.mark_op_class(cid);
            } else {
                self.mark_opaque_in_class(cid);
            }
            self.loaded_mut().classes.insert(cid, LClass { file, addr: e.addr, value_case: false });
            self.loaded_mut().tables[file as usize].classes.insert(e.addr, cid);
            if let TType::Lambda { params, .. } = &sig.rhs {
                let ids: Vec<TParamId> = params
                    .iter()
                    .map(|p| {
                        let pn = self.lname(&tasty, p.name);
                        let id = self.syms.new_tparam(pn, variance_of(p.flags));
                        self.syms.tparams[id.idx()].arity = types::hk_arity(&p.info);
                        self.loaded_mut().tables[file as usize].tparams.insert(p.addr, id);
                        id
                    })
                    .collect();
                self.syms.class_mut(cid).tparams = ids;
            }
            match owner {
                Owner::Package(p) => self.syms.enter_scoped(self.interner, p, name).class = Some(cid),
                Owner::Class(c) => {
                    let mut info = self.syms.class_mut(c);
                    let old = info.nested.insert(name, cid);
                    info.order_nested(old, cid);
                    crate::symbols::type_member_written(name);
                }
                Owner::Local => {}
            }
            return;
        }
        let aid = AliasId(self.syms.aliases.len() as u32);
        if e.deprecated {
            crate::typer::deprecation::note_deprecated();
        }
        self.syms.aliases.push(AliasInfo { upper_through_alias: false, unchecked_override: e.unchecked_override,
            name,
            owner,
            file: file_id,
            def: None,
            tparams: Vec::new(),
            rhs: ERROR,
            bounds: abstract_member.then_some((NOTHING, ANY)),
            deprecated: e.deprecated,
            js: false,
            declared_rhs: crate::tir::NO_TYPE,
            // An export's type forwarder, of scalac's or of another module of teq's (`EXPORTED`).
            exported: e.flags.has(tags::EXPORTED),
            completion_noted: false,
        });
        self.loaded_mut().aliases.insert(aid, LAlias { file, addr: e.addr });
        self.loaded_mut().tables[file as usize].aliases.insert(e.addr, aid);
        if e.qualified_private {
            self.loaded_mut().qualified_private_aliases.insert(aid, ());
        } else if e.flags.has(tags::PRIVATE) {
            self.loaded_mut().private_aliases.insert(aid, ());
        }
        if e.flags.has(tags::INFIX) {
            self.loaded_mut().infix_aliases.insert(aid, ());
        }
        match owner {
            Owner::Package(p) => self.syms.enter_package_object(p, name).alias = Some(aid),
            Owner::Class(c) => {
                // A type forwarder's class has exports, whose aliases a lookup of a class's
                // companion as a term reads (`class_exported_alias_term`).
                if e.flags.has(tags::EXPORTED) {
                    self.syms.class_mut(c).has_exports = true;
                }
                let mut info = self.syms.class_mut(c);
                let old = info.type_aliases.insert(name, aid);
                info.order_alias(old, aid);
                crate::symbols::type_member_written(name);
            }
            Owner::Local => {}
        }
    }

    fn is_compiletime_ops_object(&self, owner: Owner) -> bool {
        let Owner::Class(c) = owner else { return false };
        let Owner::Package(ops) = self.syms.class(c).owner else { return false };
        let Some(compiletime) = self.syms.pkg(ops).parent else { return false };
        let Some(scala) = self.syms.pkg(compiletime).parent else { return false };
        scala == self.b.scala_pkg
            && self.name_ref(self.syms.pkg(compiletime).name) == "compiletime"
            && self.name_ref(self.syms.pkg(ops).name) == "ops"
            && matches!(self.name_ref(self.syms.class(c).name), "int" | "string" | "boolean" | "any")
    }

    /// The std's top-level object `name` of package `p` where `owner` is a package object of
    /// `p`, which spills its members into `p`.
    fn std_object_spilled(&mut self, owner: Owner, name: Name) -> Option<ClassId> {
        let Owner::Class(o) = owner else { return None };
        let Owner::Package(p) = self.syms.class(o).owner else { return None };
        if self.syms.class(o).kind != ClassKind::Object || !types::is_package_object_name(Some(self.name_ref(self.syms.class(o).name))) {
            return None;
        }
        self.demand_std(p, name, crate::stdindex::TERM);
        let sym = self.syms.scoped(self.interner, p, name)?.term?;
        match self.syms.sym(sym).kind {
            SymKind::Object(c) if !self.in_jar(self.syms.class(c).file) => Some(c),
            _ => None,
        }
    }

    /// The `implicit`, `given` and `lazy` of an object stand on its module val.
    fn note_module_val(&mut self, file: u32, e: &Entry, owner: Owner) {
        let tasty = self.tasty(file);
        let name = self.lname(&tasty, e.name);
        if let Owner::Class(o) = owner {
            let inner = self.nested_object_of(o, name).and_then(|c| self.syms.class(c).inner_object);
            if let Some(sym) = inner {
                self.loaded_mut().syms.insert(sym, LSym { file, addr: e.addr, conversion: false });
                self.loaded_mut().tables[file as usize].terms.insert(e.addr, sym);
                // The companion `Desugar.classDef` made of a class, an enum's, a case class's or one
                // for a constructor's default getters, is eager, as the program's own is (dotty's
                // `LazyVals.transformSyntheticModule` of every synthetic module, after the pickler,
                // which writes it lazy); a written one or a trait's lazy.
                let companion = self.nested_object_of(o, name).and_then(|c| self.syms.class(c).companion.map(|k| (c, k)));
                let made = e.flags.has(tags::SYNTHETIC) && companion.is_some();
                if let (true, Some((c, k))) = (made, companion) {
                    if self.syms.class(k).kind != ClassKind::Enum {
                        self.syms.class_mut(c).synthetic_companion = true;
                    }
                    if self.syms.class(o).kind != ClassKind::Trait {
                        self.syms.sym_mut(sym).mods &= !mods::LAZY;
                    }
                }
                // An `implicit object` of a trait is a given of the trait (scalatest's
                // `UseDefaultAssertions`), found by its singleton type as the path itself.
                let given = flag_mods(e.flags) & (mods::IMPLICIT | mods::GIVEN);
                if given != 0 {
                    self.syms.sym_mut(sym).mods |= given;
                    self.syms.class_mut(o).givens.push(sym);
                }
                return;
            }
        }
        if let Some(std) = self.std_object_spilled(owner, name).and_then(|c| self.syms.class(c).module_sym) {
            self.loaded_mut().tables[file as usize].terms.insert(e.addr, std);
            return;
        }
        let Some(obj) = self.existing_object(owner, name) else { return };
        let Some(sym) = self.syms.class(obj).module_sym else { return };
        if !self.loaded.as_ref().unwrap().is_loaded_class(obj) {
            return;
        }
        self.loaded_mut().tables[file as usize].terms.insert(e.addr, sym);
        // The companion `Desugar.classDef` made for a case class or a constructor's default getters,
        // whose module val the pickle flags synthetic: the program's own made one
        // (`ClassInfo::synthetic_companion`).
        if e.flags.has(tags::SYNTHETIC) && self.syms.class(obj).companion.is_some_and(|k| self.syms.class(k).kind != ClassKind::Enum) {
            self.syms.class_mut(obj).synthetic_companion = true;
        }
        let m = flag_mods(e.flags) & (mods::IMPLICIT | mods::GIVEN | mods::LAZY);
        if m == 0 {
            return;
        }
        self.syms.sym_mut(sym).mods |= m;
        if m & (mods::IMPLICIT | mods::GIVEN) != 0 {
            match owner {
                Owner::Package(p) => self.syms.pkgs[p.idx()].givens.push(sym),
                Owner::Class(c) => self.syms.class_mut(c).givens.push(sym),
                Owner::Local => {}
            }
        }
    }

    // ---- completing classes ----

    /// Completes the jar classes whose erasure their completion decides and that nothing
    /// completed: the value classes, which erase to the type of their parameter, the opaque
    /// types, which erase to what they stand for, and the classes of a union's parts, whose
    /// erasure is their common base class. A class that only a signature names is entered and
    /// never completed, and the JVM's backend erases every type its descriptors name.
    pub fn complete_erased_jar_classes(&mut self) {
        // A completion may enter classes that are such classes in turn.
        let mut tried: FxMap<ClassId, ()> = FxMap::default();
        loop {
            let Some(loaded) = self.loaded.as_ref() else { return };
            // The classes a union's part erases through: an array's elements, a bound, a path's
            // type, a refinement's parent, an intersection's parts.
            let mut in_unions: FxMap<ClassId, ()> = FxMap::default();
            let mut work = self.types.union_parts();
            let mut seen: FxMap<TypeId, ()> = FxMap::default();
            while let Some(t) = work.pop() {
                if seen.insert(self.canon(t), ()).is_some() {
                    continue;
                }
                match self.types.get(t) {
                    Type::Class(c, args) => {
                        in_unions.insert(c, ());
                        if c == self.b.array {
                            work.extend(self.types.items(args).iter().copied());
                        }
                    }
                    Type::Param(p) | Type::AppParam(p, _) => work.push(self.syms.tparam(p).upper),
                    Type::Lambda(_, body) => work.push(body),
                    Type::Term(s) | Type::Select(_, s) => {
                        if let Some(ret) = self.syms.sym(s).sig.as_ref().map(|sig| sig.ret) {
                            work.push(ret);
                        }
                    }
                    Type::Refined(parent, _) => work.push(parent),
                    Type::Rec(body) => work.push(body),
                    Type::Inter(a, b) | Type::Union(a, b, _) => work.extend([a, b]),
                    _ => {}
                }
            }
            let mut open: Vec<ClassId> = loaded
                .classes
                .keys()
                .copied()
                .filter(|&c| {
                    let info = self.syms.class(c);
                    let opaque = info.kind == ClassKind::Opaque && !self.types.is_op_class(c);
                    info.state() == Completion::NotStarted && (info.value_class || opaque || in_unions.contains_key(&c)) && !tried.contains_key(&c)
                })
                .collect();
            if open.is_empty() {
                return;
            }
            open.sort_unstable();
            for c in open {
                tried.insert(c, ());
                self.complete_class(c);
            }
        }
    }

    /// The `TypeParamsCompleter` of a library class not yet completed: its type parameters' bounds read from its
    /// pickle (`set_tparam_bounds`), the class itself left to its completion, as dotty's unpickled class gives its
    /// type parameters and completes each one's `paramInfo` on its own (`TypeApplications.typeParams`'
    /// `tsym.typeParams`, `Checking.preCheckKind`'s `paramBounds`); once (`ClassInfo::tparams_made`), the class's
    /// completion keeping them. A kind query of an application reads them so (`Worker::class_tparam_infos`), whatever
    /// the parameters' arities: a bound reaching a constructor indirectly (`G <: P#F`) is a kind of its own.
    pub(in crate::typer) fn bound_loaded_tparams(&mut self, c: ClassId) {
        let info = self.syms.class(c);
        if info.def.is_some() || info.tparams_made || info.state().get() != Completion::NotStarted {
            return;
        }
        let opaque = info.kind == ClassKind::Opaque;
        let lc = self.loaded.as_ref().and_then(|l| l.classes.get(&c).copied());
        // An opaque type's parameters are its definition's lambda's (`typeParams` of its `TypeRef`, the lambda's
        // parameter infos, which `hasSameKindAs` compares).
        if let (true, Some(lc)) = (opaque, lc) {
            self.bound_opaque_tparams(c, lc);
            return;
        }
        // A class whose completion bounds no parameter from a pickle (a Java class, a value case): its parameters are
        // as its entry made them, marked so that a later application asks no more.
        let Some(lc) = lc.filter(|lc| !lc.value_case) else {
            self.syms.class_mut(c).tparams_made = true;
            return;
        };
        let tasty = self.tasty(lc.file);
        let tparams = Decoder::new(&tasty).class_tparams(lc.addr);
        let mut cx = MapCx::new(lc.file);
        let ids = self.syms.class(c).tparams.to_vec();
        for (tp, &id) in tparams.iter().zip(&ids) {
            self.set_tparam_bounds(&mut cx, id, &tp.info);
        }
        self.syms.class_mut(c).tparams_made = true;
    }

    /// An opaque type's parameters bounded as its definition's lambda bounds them (`TYPEDEF`'s `TypeLambda` over the
    /// parameters its entry made), once (`ClassInfo::tparams_made`): the parameter-only loader's, or its completion's.
    fn bound_opaque_tparams(&mut self, c: ClassId, lc: LClass) {
        if self.syms.class(c).tparams_made {
            return;
        }
        let tasty = self.tasty(lc.file);
        let sig = Decoder::new(&tasty).type_def_sig(lc.addr);
        if let TType::Lambda { kind: crate::tasty::tree::LambdaKind::Type, binder, params, .. } = &sig.rhs {
            let ids = self.syms.class(c).tparams.to_vec();
            // The parameters named by their definitions' addresses (the entry's tables), or by the lambda's binder.
            let mut cx = MapCx::new(lc.file);
            if *binder != 0 {
                cx.binders.push((*binder, ids.clone()));
            }
            for (p, &id) in params.iter().zip(&ids) {
                self.set_tparam_bounds(&mut cx, id, &p.info);
            }
        }
        self.syms.class_mut(c).tparams_made = true;
    }

    pub(super) fn complete_loaded_class(&mut self, c: ClassId) {
        if self.is_java_placeholder(c) {
            self.complete_java_placeholder(c);
            return;
        }
        if self.complete_java_class(c) {
            return;
        }
        let Some(lc) = self.loaded.as_ref().unwrap().classes.get(&c).copied() else {
            let targs: Vec<TypeId> = self.syms.class(c).tparams.clone().iter().map(|&p| self.types.param(p)).collect();
            let self_ty = self.types.class(c, &targs);
            let mut info = self.syms.class_mut(c);
            info.base_types.push((c, self_ty));
            info.state().set(Completion::Done);
            return;
        };
        self.loaded_mut().classes_completed += 1;
        if std::env::var_os("TEQ_CLASSPATH_DETAIL").is_some() {
            eprintln!("complete {}", self.class_path(c));
        }
        let prof = self.prof(Kind::Completion, Span::default(), About::Class(c));
        self.complete_tasty_class(c, lc);
        if let Some(p) = prof {
            self.profile.exit(p, Outcome::Found);
        }
    }

    fn complete_tasty_class(&mut self, c: ClassId, lc: LClass) {
        let tasty = self.tasty(lc.file);
        let mut decoder = Decoder::new(&tasty);
        let kind = self.syms.class(c).kind;
        if kind == ClassKind::Opaque {
            self.bound_opaque_tparams(c, lc);
            let sig = decoder.type_def_sig(lc.addr);
            let mut cx = MapCx::new(lc.file);
            // A generic opaque type's bounds stand inside its lambda (`[T] =>> (? <: B[T]) =
            // U[T]`), its parameters named by their definitions as the class's are.
            let (alias, bounds) = match (strip_lambda(&sig.rhs), &sig.opaque_bounds) {
                (TType::BoundedAlias(bounds, alias), None) => (&**alias, Some(&**bounds)),
                (alias, bounds) => (alias, bounds.as_ref()),
            };
            let under = self.map_type(&mut cx, alias);
            let js = self.names_js_type(&mut cx, alias);
            self.syms.class_mut(c).underlying = Some(under);
            self.syms.class_mut(c).underlying_js = js;
            let targs: Vec<TypeId> = self.syms.class(c).tparams.clone().iter().map(|&p| self.types.param(p)).collect();
            let self_ty = self.types.class(c, &targs);
            self.syms.class_mut(c).base_types = vec![(c, self_ty)];
            self.syms.class_mut(c).rule_prefix = 0;
            // An opaque type conforms to its declared bound; an abstract type read so, whose
            // definition is its bounds (`type +[X <: Int, Y <: Int] <: Int` of
            // `scala.compiletime.ops.int`), to its upper one.
            let upper = match (bounds, alias) {
                (Some(TType::Bounds(_, hi)), _) | (None, TType::Bounds(_, hi)) => Some(&**hi),
                _ => None,
            };
            if let Some(hi) = upper {
                let bound = self.map_type(&mut cx, hi);
                // A bound that is no class (`A & B`) gives the base types of the classes it
                // gives (`opaque_bound_bases`).
                self.syms.class_mut(c).parents = vec![bound];
                if !matches!(self.types.get(bound), Type::Class(..)) {
                    let bases = self.opaque_bound_bases(bound);
                    self.syms.class_mut(c).base_types.extend(bases);
                }
                if let Type::Class(bc, bargs) = self.types.get(bound) {
                    self.complete_class(bc);
                    let subst: Subst = self.syms.class(bc).tparams.iter().copied().zip(self.types.items(bargs).iter().copied()).collect();
                    let inherited: Vec<(ClassId, TypeId)> = self.syms.class(bc).base_types.clone();
                    for (x, xt) in inherited {
                        let t = self.types.subst(xt, &subst);
                        self.syms.class_mut(c).base_types.push((x, t));
                    }
                }
            }
            self.syms.class_mut(c).state().set(Completion::Done);
            return;
        }
        if lc.value_case {
            let (sig, rhs) = crate::tasty::terms::TermDecoder::new(&mut decoder).def_with_body(lc.addr);
            let mut cx = MapCx::new(lc.file);
            let mut parents = Vec::new();
            if let Some(anon) = rhs.as_ref().and_then(bodies::enum_value_template) {
                let loaded = self.loaded.as_ref().unwrap();
                let product = loaded.cp.is_products(loaded.file(lc.file).cp);
                for p in &anon.template.parents {
                    let (call, _) = bodies::parent_call_tree(p, product);
                    if bodies::template_parent_type(&tasty, call).is_none() {
                        continue;
                    }
                    let ty = self.map_type(&mut cx, &decoder.call_type(p.at));
                    if !self.types.named_class(ty).is_some_and(|k| self.enum_synthetic_class(k)) {
                        parents.push(ty);
                    }
                }
            } else {
                parents.push(self.map_type(&mut cx, &sig.ret));
            }
            if let Some(m) = self.mirror_parent(c) {
                parents.push(self.types.class(m, &[]));
            }
            self.set_loaded_parents(c, parents, true);
            self.syms.class_mut(c).state().set(Completion::Done);
            return;
        }
        let sig = decoder.class_sig(lc.addr);
        let mut cx = MapCx::new(lc.file);
        let ids = self.syms.class(c).tparams.to_vec();
        // Parameters bounded already by their own completer (`bound_loaded_tparams`) keep their bounds.
        if !self.syms.class(c).tparams_made {
            for (tp, &id) in sig.tparams.iter().zip(&ids) {
                self.set_tparam_bounds(&mut cx, id, &tp.info);
            }
        }
        let mut parents: Vec<TypeId> = sig.parents.iter().map(|p| self.map_type(&mut cx, p)).collect();
        // A case object and a companion, an inner one too, are read as the program's own: of the
        // parents teq's writer appends after the declared ones, as many as the pickle's origins
        // record (kind 11), the mirrors (a case object's `Mirror.Singleton`, a companion's), which
        // teq's typer gives by its rules, are taken off; the `Product` and `Serializable` of
        // dotty's `Desugar.classDef` stay, as a case class's and an enum's `Enum` do.
        let object = kind == ClassKind::Object || self.syms.class(c).inner_object.is_some();
        if object && self.loaded.as_ref().map_or(false, |l| l.is_product_class(c)) {
            let appended = match &self.loaded.as_ref().unwrap().file(lc.file).provenance {
                crate::tasty::origins::Found::Read(o) => o.appended.binary_search_by_key(&lc.addr, |&(a, _)| a).ok().map_or(0, |i| o.appended[i].1),
                _ => 0,
            };
            let keep = parents.len().saturating_sub(appended as usize);
            let tail = parents.split_off(keep);
            // A case object's `Mirror.Singleton` and a companion's mirror stay, as its source's
            // (`mirror_parent`).
            for p in tail {
                if matches!(self.types.get(p), Type::Class(pc, _) if self.is_desugared_parent(pc)) {
                    parents.push(p);
                }
            }
        }
        if let Some((_, t)) = sig.self_type.as_ref().filter(|_| !sig.mods.flags.has(tags::OBJECT)) {
            let declared = self.map_type(&mut cx, t);
            self.syms.class_mut(c).declared_self = Some(declared);
        }
        self.set_loaded_parents(c, parents, true);
        if sig.mods.flags.has(tags::SEALED) {
            self.enter_sealed_children(c, &mut cx, &sig.mods.annots);
        }
        if let Some(text) = sig.mods.implicit_not_found.and_then(|n| self.tasty(cx.file).simple(n).map(str::to_string)) {
            self.loaded_mut().implicit_not_found.insert(c, text);
        }
        if let Some(ctor) = &sig.ctor {
            self.enter_loaded_ctor(c, &mut cx, ctor, &sig.accessors);
            self.enter_loaded_ctor_access(c, cx.file, &ctor.mods);
        }
        // A statement of the template, which a construction runs: the class has initialisation,
        // as dotty's `indexStats` clears `NoInits` for one (`no_inits`), as the namer marks a
        // source class's.
        if sig.index.statements {
            self.syms.class_mut(c).has_statements = true;
        }
        // As in source (`resolve.rs`): the values of an enum with parameters, a superclass or an
        // initialiser in its body (a val with a right side, a statement), or of a class's enum,
        // are created by its companion, in order, with the arguments their cases pass and the
        // enclosing instance, so that a lookup while they are made answers as
        // `DesugarEnums.enumScaffolding`'s `$values` does.
        if kind == ClassKind::Enum {
            let info = self.syms.class(c);
            let instance = matches!(info.owner, Owner::Class(o) if !matches!(self.syms.class(o).kind, ClassKind::Object | ClassKind::Builtin));
            let initialisers = sig.index.statements
                || sig.index.members.iter().any(|m| {
                    (m.tag == tags::VALDEF && m.has_body && !m.flags.has(tags::LAZY)) || (m.tag == tags::DEFDEF && m.flags.has(tags::GIVEN))
                });
            if instance || info.superclass.is_some() || info.ctor.iter().any(|cl| !cl.params.is_empty()) || initialisers {
                self.syms.class_mut(c).stateful = true;
            }
        }
        // A companion that declares an `apply` of its own next to the synthetic one keeps both:
        // they are alternatives of one name.
        let explicit_apply = sig.index.members.iter().any(|m| {
            m.tag == tags::DEFDEF && !m.flags.has(tags::SYNTHETIC) && self.tasty(lc.file).simple(m.name) == Some("apply")
        });
        // A Scala 2 macro definition kept in a cross-built library beside its `inline` twin
        // (munit's `Location.generate`) has nothing teq could run; one on its own
        // (scala-library's `StringContext.s`) is a member like any other.
        let inline_names: Vec<_> = sig.index.members.iter().filter(|m| m.tag == tags::DEFDEF && m.flags.has(tags::INLINE)).map(|m| m.name).collect();
        for e in &sig.index.members {
            if e.tag == tags::DEFDEF && e.flags.has(tags::MACRO) && !e.flags.has(tags::INLINE) && inline_names.contains(&e.name) {
                continue;
            }
            self.enter_loaded_member(c, lc.file, e, explicit_apply);
        }
        if self.syms.class(c).base_types.len() > 1 {
            self.mark_members_meeting_inherited(c);
            self.join_unrelated_inherited(c);
        }
        // A trait whose vars have initialisers runs them in the constructor of each class that
        // mixes it in, which the class has to know before the trait's body is compiled; its
        // vals are lazy fields on JavaScript and run there too on the JVM.
        // A val that implements an ancestor's def stays eager too (`ZIOAppDefault.bootstrap`).
        // A product's trait is another module's program: its vals and its statements run as the
        // whole program's do. On the JVM a jar trait's statements are its
        // `$init$`'s, which every class mixing it in calls, as scalac's `Mixin` does.
        // `TreeUnpickler.indexStats`' `NoInits` (`normalizeFlags` makes a module's val lazy).
        // A Scala 2 pickle's class by `Scala2Unpickler`'s convention: a class is never without an initialiser; a
        // trait is where its pickle holds no constructor (`doEnsureConstructor`: "Scala 2 traits have a
        // constructor iff they have initialization code"), for which the transcoding writes one without a body.
        let read_no_inits = if self.loaded.as_ref().is_some_and(|l| l.is_scala2_pickle_class(c)) {
            kind == ClassKind::Trait && sig.ctor.as_ref().map_or(true, |ctor| ctor.body.is_none())
        } else {
            !sig.index.statements
                && sig.index.members.iter().all(|e| e.tag != tags::VALDEF || !e.has_body || e.flags.has(tags::LAZY) || e.flags.has(tags::OBJECT))
        };
        self.syms.class_mut(c).read_no_inits = read_no_inits;
        // The primary constructor's `STABLE` as the pickle holds it (`ClassInfo::read_ctor_stable`).
        let read_ctor_stable = sig.ctor.as_ref().is_some_and(|ctor| ctor.mods.flags.has(tags::STABLE));
        self.syms.class_mut(c).read_ctor_stable = read_ctor_stable;
        // The emitters' record of a library class (`elaborate::class_no_inits_recorded`): a jar's
        // as its pickle reads; a product's is left to the records, which hold the source rule
        // (`TreeInfo.defKind`: a lazy val or a parameterless given with a right-hand side
        // initialises), so that a module built against the products emits what the whole build
        // emits (the pickle's `indexStats` leaves lazy vals out, and `Givens$()` would be a pure
        // path there alone).
        let product_class = self.loaded.as_ref().map_or(false, |l| l.is_product_class(c));
        self.syms.class_mut(c).no_inits_recorded = if product_class { 0 } else if read_no_inits { 1 } else { 2 };
        if kind == ClassKind::Trait {
            let tasty = self.tasty(lc.file);
            let product = self.loaded.as_ref().map_or(false, |l| l.is_product_class(c));
            let eager = self.jvm || product;
            let has_statements = (eager && sig.index.statements)
                || sig.index.members.iter().any(|e| {
                    e.tag == tags::VALDEF && e.has_body && !e.flags.has(tags::OBJECT) && !e.flags.has(tags::LAZY) && {
                        let name = self.tasty_name(&tasty, tasty.source_name(e.name));
                        eager || e.flags.has(tags::MUTABLE) || self.syms.class(c).members.get(&name).map_or(false, |&m| self.implements_def(c, m))
                    }
                });
            self.syms.class_mut(c).has_statements |= has_statements;
        }
        self.syms.class_mut(c).state().set(Completion::Done);
        if kind == ClassKind::Trait && product_class {
            self.import_super_accessors(c, lc.file, &sig.index.members);
        }
        // The names the members go by in JavaScript are settled before any call to them is
        // walked: the reach dispatches by name, and a watch session's later builds meet the
        // names as settled. They are settled once the outermost completion is done, since
        // naming decodes signatures, which may name the alias or class being completed.
        if !self.jvm {
            self.pending_library_names.push(c);
        }
    }

    /// The children of a sealed class are its `@Child[C]` annotations, so that a match over it
    /// knows them before any of them is completed: in the order of their definitions, the
    /// annotations' reversed, as dotty's `SymDenotation.children` reads them (each child's
    /// annotation is prepended as it is entered). One a completed child entered already keeps
    /// its place among them.
    fn enter_sealed_children(&mut self, c: ClassId, cx: &mut MapCx, annots: &[TType]) {
        let tasty = self.tasty(cx.file);
        let mut ordered: Vec<ClassId> = Vec::new();
        for a in annots.iter().rev() {
            let TType::Applied(class, args) = a else { continue };
            let is_child = matches!(&**class, TType::TypeRef(_, n) if tasty.simple(*n) == Some("Child"));
            if !is_child || args.len() != 1 {
                continue;
            }
            // teq's tuple classes stand in for the library's, which `Tuple` lists.
            let is_tuple = matches!(&args[0], TType::TypeRef(_, n) if tasty.simple(*n).map_or(false, |s| s.starts_with("Tuple")));
            if is_tuple {
                continue;
            }
            // `Red.type` names a value case through its val, whose type is the enum itself.
            let k = match self.sealed_child_term(cx, &args[0]) {
                Some(k) => k,
                None => {
                    // The child's class whatever its prefix (`parent.classSymbol` as the
                    // annotation registered it).
                    let child = self.map_type(cx, &args[0]);
                    match self.types.get(self.types.strip_nested(child)) {
                        Type::Class(k, _) => k,
                        _ => continue,
                    }
                }
            };
            if k != c && !ordered.contains(&k) {
                ordered.push(k);
            }
        }
        let entered = std::mem::take(&mut self.syms.class_mut(c).children);
        for k in entered {
            if !ordered.contains(&k) {
                ordered.push(k);
            }
        }
        self.syms.class_mut(c).children = ordered;
    }

    /// The ordinal of a product's enum case, the case at `addr` of the enum's companion: its
    /// place among the companion's cases in the source, value and class cases alike, as the
    /// compiler numbers them (the definitions' points of the origins, kind 1). `None` for a jar's
    /// or a pickle without the points.
    fn product_case_ordinal(&mut self, companion: ClassId, addr: Addr) -> Option<u32> {
        let loaded = self.loaded.as_ref()?;
        let lc = *loaded.classes.get(&companion)?;
        if !loaded.is_product_class(companion) {
            return None;
        }
        let crate::tasty::origins::Found::Read(o) = &loaded.file(lc.file).provenance else { return None };
        let point = |a: Addr| o.definitions.binary_search_by_key(&a, |&(d, _)| d).ok().map(|i| o.definitions[i].1);
        let tasty = self.tasty(lc.file);
        let sig = Decoder::new(&tasty).class_sig(lc.addr);
        let mut cases: Vec<(u32, Addr)> = sig.index.members.iter().filter(|m| m.flags.has(tags::ENUM) && m.flags.has(tags::CASE)).map(|m| point(m.addr).map(|p| (p, m.addr))).collect::<Option<_>>()?;
        cases.sort_unstable();
        cases.iter().position(|&(_, a)| a == addr).map(|i| i as u32)
    }

    /// The ordinal a pickled enum case states (dotty's `DesugarEnums.nextOrdinal` numbers the
    /// cases, value and class alike, in their order of declaration): a class case's `ordinal`, a
    /// value case's `$new(n, "A")` or the `ordinal` of the anonymous class it makes. A jar lists
    /// the class cases first, so its order is not the cases'.
    fn encoded_case_ordinal(&mut self, file: u32, addr: Addr, is_class: bool) -> Option<u32> {
        use crate::tasty::terms::{Stat, Term, TermDecoder, TermKind};
        use crate::tasty::tree::Const;
        fn int(t: &Term) -> Option<u32> {
            match &t.kind {
                TermKind::Const(Const::Int(n)) => u32::try_from(*n).ok(),
                TermKind::Typed(e, ..) | TermKind::Inlined { expansion: e, .. } => int(e),
                _ => None,
            }
        }
        fn ordinal_def(tasty: &TastyFile, stats: &[Stat]) -> Option<u32> {
            stats.iter().find_map(|s| match s {
                Stat::Def(sig, Some(body)) if tasty.simple(sig.name) == Some("ordinal") => int(body),
                _ => None,
            })
        }
        fn value(tasty: &TastyFile, t: &Term, case: &str) -> Option<u32> {
            match &t.kind {
                TermKind::Typed(e, ..) | TermKind::Inlined { expansion: e, .. } => value(tasty, e, case),
                TermKind::Apply(_, args) => match args.as_slice() {
                    [n, name] if matches!(&name.kind, TermKind::Const(Const::Str(s)) if tasty.name(*s) == case) => int(n),
                    _ => None,
                },
                TermKind::Block(stats, _) => stats.iter().find_map(|s| match s {
                    Stat::Class(cd) => ordinal_def(tasty, &cd.template.stats),
                    _ => None,
                }),
                _ => None,
            }
        }
        let tasty = self.tasty(file);
        let mut decoder = Decoder::new(&tasty);
        let mut terms = TermDecoder::new(&mut decoder);
        if is_class {
            let cd = terms.class_def(addr);
            return ordinal_def(&tasty, &cd.template.stats);
        }
        let (sig, body) = terms.def_with_body(addr);
        let case = tasty.simple(sig.name)?.to_string();
        value(&tasty, &body?, &case)
    }

    fn sealed_child_term(&mut self, cx: &mut MapCx, t: &TType) -> Option<ClassId> {
        let sym = match t {
            TType::TermRef(..) | TType::LocalTerm(..) => self.path_term(cx, t)?,
            _ => return None,
        };
        match self.syms.sym(sym).kind {
            SymKind::EnumValue(k) | SymKind::Object(k) => Some(k),
            _ => None,
        }
    }

    pub(super) fn set_tparam_bounds(&mut self, cx: &mut MapCx, id: TParamId, info: &TType) {
        let mut declared_upper = crate::tir::NO_TYPE;
        let (lower, upper) = match info {
            TType::Bounds(lo, hi) => {
                let (upper, view) = self.map_declared(cx, hi, |w, cx| w.map_bound(cx, hi, true));
                declared_upper = view;
                (self.map_bound(cx, lo, false), upper)
            }
            // `F2[x] >: F[x]`: a lambda over the bounds, each bound a lambda of its own.
            TType::Lambda { result, .. } if matches!(**result, TType::Bounds(..)) => (self.map_bound(cx, info, false), self.map_bound(cx, info, true)),
            TType::Lambda { .. } => (NOTHING, self.map_bound(cx, info, true)),
            other => (NOTHING, self.map_bound(cx, other, true)),
        };
        let lambda = match info {
            TType::Bounds(_, hi) => &**hi,
            other => other,
        };
        let hk_variances: Vec<i8> = match lambda {
            TType::Lambda { params, .. } => params
                .iter()
                .map(|p| variance_of(p.flags))
                .collect(),
            _ => Vec::new(),
        };
        let p = &mut self.syms.tparams[id.idx()];
        p.lower = lower;
        p.upper = upper;
        p.declared_upper = declared_upper;
        if hk_variances.iter().any(|&v| v != 0) {
            p.hk_variances = hk_variances.into();
        }
    }

    /// A bound of a type parameter: `Any` and `Nothing` stay the absent bounds, a type lambda
    /// over bounds keeps its result as the bound of a higher-kinded parameter.
    fn map_bound(&mut self, cx: &mut MapCx, t: &TType, upper: bool) -> TypeId {
        match t {
            TType::Lambda { kind: crate::tasty::tree::LambdaKind::Type, params, result, binder } => {
                let inner = match &**result {
                    TType::Bounds(lo, hi) => if upper { &**hi } else { &**lo },
                    other => other,
                };
                // `[X..] =>> Any` is kept as the parameter's arity and variances alone where each of its parameters is
                // `TypeBounds.empty` (the source's `F[_]`); one bounded or of a kind of its own (`CC[G[_]]`) keeps the
                // lambda, the parameters' infos the kind queries read (`typeParams`).
                let empty_params = || {
                    params.iter().all(|p| matches!(&p.info, TType::Bounds(lo, hi) if self.is_open_bound(cx, lo, false) && self.is_open_bound(cx, hi, true)))
                };
                if self.is_open_bound(cx, inner, upper) && (!upper || empty_params()) {
                    return if upper { ANY } else { NOTHING };
                }
                let lambda = TType::Lambda { kind: crate::tasty::tree::LambdaKind::Type, params: params.clone(), result: Box::new(inner.clone()), binder: *binder };
                self.map_type_ctor(cx, &lambda)
            }
            other => {
                if self.is_open_bound(cx, other, upper) {
                    return if upper { ANY } else { NOTHING };
                }
                self.map_type(cx, other)
            }
        }
    }

    pub(super) fn is_open_bound(&self, cx: &MapCx, t: &TType, upper: bool) -> bool {
        let tasty = self.tasty(cx.file);
        match t {
            TType::TypeRef(prefix, n) => {
                // `AnyKind` bounds a parameter of any kind (shapeless3's `Kind[Up <: AnyKind, ...]`).
                let open = tasty.simple(*n) == Some(if upper { "Any" } else { "Nothing" }) || (upper && tasty.simple(*n) == Some("AnyKind"));
                open && matches!(&**prefix, TType::Package(p) if tasty.simple(*p) == Some("scala"))
            }
            _ => false,
        }
    }

    /// Base types through the linearisation, without the checks a source class gets: the
    /// library was checked by scalac. `pickled`: the parents are a pickle's, in its order (TASTy's, or a Scala 2
    /// pickle's as transcoded), not a class file's.
    fn set_loaded_parents(&mut self, c: ClassId, parents: Vec<TypeId>, pickled: bool) {
        if !self.syms.class(c).base_types.is_empty() {
            self.clear_base_caches();
        }
        let targs: Vec<TypeId> = self.syms.class(c).tparams.clone().iter().map(|&p| self.types.param(p)).collect();
        let self_ty = self.types.class(c, &targs);
        let mut linearisations: Vec<Vec<(ClassId, TypeId)>> = Vec::with_capacity(parents.len());
        let mut parent_types = Vec::new();
        let mut superclass: Option<ClassId> = None;
        let kind = self.syms.class(c).kind;
        // A trait whose first parent is `Any` as completed and dealiased, written so or through an
        // alias, is universal (`mods::UNIVERSAL`), as a source trait is (dotty's
        // `Namer.ensureFirstIsClass`).
        if kind == ClassKind::Trait && parents.first().is_some_and(|&p| self.deref_alias_canonical(p) == ANY) {
            self.syms.class_mut(c).mods |= mods::UNIVERSAL;
        }
        for (i, pt) in parents.into_iter().enumerate() {
            let pt = self.deref_alias(pt);
            // A class nested in a class through its prefix: its base types seen from the prefix,
            // as a source class's (`set_parents`).
            let (class_pt, prefix) = match self.types.get(pt) {
                Type::Nested(p, class) => (class, Some(p)),
                _ => (pt, None),
            };
            let Type::Class(pc, pargs) = self.types.get(class_pt) else { continue };
            // A Java class that only a signature named is read where it is a parent, the JDK's as
            // the class path's: a library's Scala class extends that class's own parents through
            // it (zio's `RingBuffer` its Java padding classes, a class below `java.awt.Point` its
            // `Point2D`), as dotty's base classes complete every parent
            // (`ClassDenotation.baseClasses`). Where no JDK is found a JDK parent stays unread, and
            // a build that asks nothing of the JDK (for JavaScript, a check) goes on without one.
            let jdk_placeholder = self.loaded.as_ref().and_then(|l| l.java.placeholder(pc)).is_some_and(|(p, _)| self.jdk_rooted(p));
            if !jdk_placeholder || self.open_jdk_for(None) {
                self.complete_class(pc);
            }
            let pinfo = self.syms.class(pc);
            if pinfo.state() == Completion::InProgress || pinfo.kind == ClassKind::Builtin {
                if pc == self.b.any_val && kind == ClassKind::Class {
                    self.syms.class_mut(c).value_class = true;
                }
                continue;
            }
            // Nothing is emitted for a native JS class, so extending one costs no inheritance.
            if pinfo.kind == ClassKind::Class && pinfo.js == JsKind::Native {
            } else if pinfo.kind == ClassKind::Class && (kind != ClassKind::Trait || (pickled && i == 0)) {
                // A trait's superclass, which what mixes it in extends, is its first parent where that is a class
                // (dotty's `ClassDenotation.superClass`): a pickle's first parent, `Namer.ensureFirstIsClass` having put
                // the class parent first (`Object` where there is none). A class file lists an interface's parents
                // without `Object`, and an interface has no class parent: a class among them is a stand-in the std
                // plays for an interface (`java.util.ListIterator`).
                superclass = Some(pc);
            } else if pinfo.kind == ClassKind::Enum && kind == ClassKind::EnumCase && pinfo.superclass.is_some() {
                // As in source: the cases of an enum that extends a class are subclasses of
                // the enum, which passes its arguments on to that class.
                superclass = Some(pc);
            } else if let Some(sc) = pinfo.superclass {
                if superclass.map_or(true, |s| self.syms.class(sc).base_types.iter().any(|&(b, _)| b == s)) {
                    superclass = Some(sc);
                }
            }
            if pinfo.mods & mods::SEALED != 0 && !self.syms.class(pc).children.contains(&c) {
                self.syms.class_mut(pc).children.push(c);
            }
            parent_types.push(pt);
            let subst: Subst = self.syms.class(pc).tparams.iter().copied().zip(self.types.items(pargs).iter().copied()).collect();
            let inherited: Vec<(ClassId, TypeId)> = self.syms.class(pc).base_types.clone();
            let mut seen: Vec<(ClassId, TypeId)> = inherited.into_iter().map(|(bc, bt)| (bc, self.types.subst(bt, &subst))).collect();
            if let Some(p) = prefix {
                for (_, bt) in seen.iter_mut() {
                    *bt = self.outer_seen_from(*bt, p, pc);
                }
            }
            linearisations.push(seen);
        }
        let (base, _, merged) = self.linearise(c, self_ty, linearisations.into_iter().map(super::resolve::ParentBases::Seen).collect(), false);
        if let Some(parent) = superclass {
            let subclasses = &mut self.syms.class_mut(parent).subclasses;
            if !subclasses.contains(&c) {
                subclasses.push(c);
            }
        }
        // A pickled class's mirror parent is one its reader's typer sees (`PostTyper` ran before the
        // pickler): no rule prefix of it (`ClassInfo::post_typer_bases`).
        let rule_prefix = base.iter().skip(1).take(4).take_while(|&&(b, _)| self.is_desugared_parent(b) && !self.is_mirror_class(b)).count() as u8;
        debug_assert!(base[1..1 + rule_prefix as usize].iter().all(|&(b, _)| self.brings_walks_nothing(b)), "a class Desugar.classDef gives brings {} what a walk passing over it misses", self.class_path(c));
        // As a source class's (`Worker::complete_class`): a trait or class holding member classes
        // gives them too, ultraviolet's `vec4` of `ShaderDSLTypes` to `object syntax`.
        let inherits_types = base.iter().skip(1).any(|&(b, _)| {
            let bi = self.syms.class(b);
            !bi.type_aliases.is_empty()
                || bi.inherits_types
                || bi.nested.values().any(|&n| self.is_opaque_path_class(n))
                || (bi.kind != ClassKind::Object && !bi.nested.is_empty())
        });
        let has_native_base = base.iter().skip(1).any(|&(b, _)| self.syms.class(b).js == JsKind::Native);
        let no_inherited_extensions = base.iter().skip(1).all(|&(b, _)| self.syms.class(b).extensions.is_empty());
        let mut info = self.syms.class_mut(c);
        info.parents = parent_types;
        info.base_types = base;
        info.rule_prefix = rule_prefix;
        info.superclass = superclass;
        info.inherits_types = inherits_types;
        info.no_inherited_extensions = no_inherited_extensions;
        if has_native_base && info.js == JsKind::Scala {
            info.js = JsKind::Object;
        }
        if let Some(declared) = info.declared_self {
            info.this_type = Some(self.types.inter(self_ty, declared));
        }
        drop(info);
        self.note_meets(c, &merged);
    }

    /// A loaded class's primary constructor has the access its pickle declares, whole, as a source class's has:
    /// `private`, `protected`, and a qualifier with what it names (`Loaded::ctor_within`), which a creation asks
    /// (`Worker::creation_accessible`).
    fn enter_loaded_ctor_access(&mut self, c: ClassId, file: u32, m: &crate::tasty::tree::Mods) {
        if m.flags.has(tags::PRIVATE) {
            self.syms.class_mut(c).mods |= mods::PRIVATE_CTOR;
        }
        if m.flags.has(tags::PROTECTED) {
            self.syms.class_mut(c).mods |= mods::PROTECTED_CTOR;
        }
        if let Some(q) = m.within_name.clone().filter(|_| m.within.is_some()) {
            let tasty = self.tasty(file);
            let full = tasty.name(tasty.source_name(q.name));
            let within = self.interner.intern(full.rsplit('.').next().unwrap_or(&full));
            let path = q.pkg.then(|| self.interner.intern(&full));
            self.loaded_mut().ctor_within.insert(c, (within, path));
        }
    }

    /// The parameter types of the loaded class `c`'s constructor, clause by clause, read again
    /// from its pickle with the private aliases of the class `k` seen from `prefix`
    /// (`private_alias_prefix`): what its companion's `apply` takes as selected on an instance of
    /// a subclass of `k` (`TypeOps.asSeenFrom`).
    pub(in crate::typer) fn loaded_ctor_types_seen_from(&mut self, c: ClassId, k: ClassId, prefix: TypeId) -> Option<Vec<Vec<TypeId>>> {
        let lc = *self.loaded.as_ref()?.classes.get(&c)?;
        if lc.value_case || self.syms.class(c).kind == ClassKind::Opaque {
            return None;
        }
        let tasty = self.tasty(lc.file);
        let mut decoder = Decoder::new(&tasty);
        let sig = decoder.class_sig(lc.addr);
        let ctor = sig.ctor.as_ref()?;
        let mut cx = MapCx::new(lc.file);
        let outer = std::mem::replace(&mut self.private_alias_prefix, Some((k, prefix)));
        let mut out = Vec::new();
        for clause in &ctor.clauses {
            let Clause::Terms(ps) = clause else { continue };
            out.push(ps.iter().map(|p| self.map_param_type(&mut cx, &p.ty).0).collect());
        }
        self.private_alias_prefix = outer;
        Some(out)
    }

    /// A loaded member's `private[p]` or `protected[p]` (dotty's `privateWithin`, `TreeUnpickler` reading
    /// `PRIVATEqualified` and `PROTECTEDqualified`): the qualifier's simple name in `Loaded::access_within`, beside
    /// whether it is protected, and `QUALIFIED` on the member.
    fn enter_access_within(&mut self, tasty: &TastyFile, sym: SymId, q: crate::tasty::tree::Qualifier, private: bool) {
        let full = tasty.name(tasty.source_name(q.name));
        let within = self.interner.intern(full.rsplit('.').next().unwrap_or(&full));
        self.loaded_mut().access_within.insert(sym, (within, !private));
        if q.pkg {
            let path = self.interner.intern(&full);
            self.loaded_mut().access_within_pkg.insert(sym, path);
        }
        self.syms.sym_mut(sym).mods |= crate::ast::mods::QUALIFIED;
    }

    fn enter_loaded_ctor(&mut self, c: ClassId, cx: &mut MapCx, ctor: &DefSig, accessors: &[crate::tasty::tree::Param]) {
        let tasty = self.tasty(cx.file);
        let file_id = self.syms.class(c).file;
        let mut clauses = Vec::new();
        let mut syms_per_clause = Vec::new();
        // The constructor's type parameters are the class's under addresses of their own.
        let class_tparams = self.syms.class(c).tparams.to_vec();
        let mut i = 0;
        for clause in &ctor.clauses {
            if let Clause::Types(ps) = clause {
                for p in ps {
                    if let Some(&id) = class_tparams.get(i) {
                        self.loaded_mut().tables[cx.file as usize].tparams.insert(p.addr, id);
                    }
                    i += 1;
                }
            }
        }
        let mut first_terms = true;
        for clause in &ctor.clauses {
            let Clause::Terms(ps) = clause else { continue };
            let is_using = is_using_clause(ps);
            let mut sig = ClauseSig { params: Vec::with_capacity(ps.len()), is_using, is_implicit: is_implicit_clause(ps) };
            let mut syms = Vec::with_capacity(ps.len());
            for p in ps {
                let name = self.lname(&tasty, p.name);
                let accessor = accessors.iter().find(|a| a.name == p.name);
                let flags = accessor.map_or(p.flags, |a| a.flags);
                let mut m = flag_mods(flags) & !mods::FINAL;
                let is_field = !flags.has(tags::PRIVATE) || flags.has(tags::CASEACCESSOR);
                if is_field {
                    m |= mods::FIELD;
                    m &= !mods::PRIVATE;
                } else {
                    m |= mods::PRIVATE;
                }
                let kind = if flags.has(tags::MUTABLE) { SymKind::Var } else { SymKind::Val };
                let (ty, by_name, repeated) = self.map_param_type(cx, &p.ty);
                // A case class's field whose type names an alias of a primitive class, which its
                // equality orders as a reference (`SymInfo::declared_alias`).
                let primitive = match self.types.get(ty) {
                    Type::Class(k, _) if self.syms.class(k).kind == ClassKind::Builtin => Some(self.syms.class(k).name),
                    _ => None,
                };
                let declared_alias = match primitive {
                    Some(k) if first_terms && self.syms.class(c).mods & mods::CASE != 0 => self.pickled_alias(cx, &p.ty, k),
                    _ => None,
                };
                let field_ty = match (repeated, self.seq_class()) {
                    (true, Some(seq)) => self.applied_class(seq, &[ty]),
                    _ => ty,
                };
                let sym = self.syms.new_sym(name, kind, m, Owner::Class(c), file_id, None, Span::default());
                {
                    let mut s = self.syms.sym_mut(sym);
                    s.sig = Some(Arc::new(MethodSig::value(field_ty)));
                    s.state().set(Completion::Done);
                    s.by_name = by_name;
                    s.set_declared_alias(declared_alias);
                }
                if let Some((q, private)) = accessor.map_or(p.within, |a| a.within) {
                    self.enter_access_within(&tasty, sym, q, private);
                }
                if is_context_bound_name(&tasty, p.name) {
                    self.syms.context_bounds.insert(sym, ());
                }
                if !self.syms.class(c).members.contains_key(&name) {
                    self.register_term(Owner::Class(c), sym);
                }
                if is_using {
                    self.syms.class_mut(c).givens.push(sym);
                }
                // A body names the field by the constructor parameter or its accessor
                // (`quote[From](source)` in `TransformerInto.transform`), whichever it read first.
                let terms = &mut self.loaded_mut().tables[cx.file as usize].terms;
                for addr in std::iter::once(p.addr).chain(accessor.map(|a| a.addr)) {
                    terms.entry(addr).or_insert(sym);
                }
                if let Some(text) = p.implicit_not_found.and_then(|n| tasty.simple(n).map(str::to_string)) {
                    self.loaded_mut().param_not_found.insert(sym, text);
                }
                sig.params.push(ParamSig { name, ty, by_name, repeated, has_default: p.flags.has(tags::HASDEFAULT), sym });
                syms.push(sym);
            }
            clauses.push(sig);
            first_terms = false;
            syms_per_clause.push(syms);
        }
        // `class C` is pickled with the empty clause of `class C()`; a case class has its clause
        // whatever it holds (`case class C()`), as the program's own.
        let case_class = self.syms.class(c).mods & mods::CASE != 0 && self.syms.class(c).kind == ClassKind::Class;
        if clauses.len() == 1 && clauses[0].params.is_empty() && !clauses[0].is_using && !case_class {
            clauses.clear();
            syms_per_clause.clear();
        }
        let mut info = self.syms.class_mut(c);
        info.ctor = clauses;
        info.ctor_syms = syms_per_clause;
    }

    fn enter_loaded_member(&mut self, c: ClassId, file: u32, e: &Entry, explicit_apply: bool) {
        let tasty = self.tasty(file);
        let f = e.flags;
        let super_member = if e.tag == tags::DEFDEF && !e.has_body && (f.has(tags::ARTIFACT) || f.has(tags::SCALA2SUPERACCESSOR))
            && self.syms.class(c).kind == ClassKind::Trait {
            super_accessor_member(&tasty, e.name)
        } else {
            None
        };
        if ((f.has(tags::ARTIFACT) || f.has(tags::SCALA2SUPERACCESSOR)) && super_member.is_none()) || f.has(tags::OBJECT) {
            return;
        }
        let product = self.loaded.as_ref().map_or(false, |l| l.cp.is_products(l.file(file).cp));
        if tasty.simple(e.name) == Some("<init>") {
            self.enter_loaded_secondary_ctor(c, file, e);
            return;
        }
        // A synthetic definition is a member as written (dotty's `TreeUnpickler.readNewDef`
        // reads every one), a case class's selectors `_N` (`Desugar.productElemMeths`), the field
        // of a tuple pattern in a class body (`val (a, b) = ..` is a synthetic `$1` the
        // accessors read) and an inline accessor among them, but those teq supplies itself, as it
        // does for a class of the build (`supplied_synthetic`). Of `apply`, it keeps the one of
        // the companion of an enum case: a plain case class's companion is applied through the
        // constructor, as the program's own are; another module's classes are the program's own
        // as teq compiles them, a case class or an enum case made by its constructor there too,
        // whatever `apply` the companion writes itself. A companion nested in a class keeps its
        // `apply`: a member of the companion (`Desugar.classDef`), which constructs with the
        // companion's own enclosing instance, and which a jar's bodies call on the companion,
        // its `this` included.
        if f.has(tags::SYNTHETIC) && !f.has(tags::CASEACCESSOR) && super_member.is_none() {
            let supplied = match tasty.simple(e.name) {
                // A product's is a member of its companion, as `Desugar.classDef` makes it; a
                // library's static case companion's stands for the constructor, as before.
                Some("apply") => !product && self.is_plain_case_companion(c) && !explicit_apply && self.syms.class(c).inner_object.is_none(),
                Some(n) => supplied_synthetic(n),
                // A derived name is one teq derives itself (a default getter from its parameter's
                // default, a super accessor), but an inline accessor's and a pattern field's.
                None => !tasty.is_inline_accessor(e.name) && !is_pattern_field(&tasty, e),
            };
            if supplied {
                return;
            }
        }
        if e.tag == tags::TYPEDEF {
            return;
        }
        let name = self.lname(&tasty, e.name);
        let file_id = self.syms.class(c).file;
        let mut m = entry_mods(e);
        // A given without a body is abstract too: an old-style abstract given, a def, or with
        // `HASDEFAULT` a deferred given (dotty's `Namer` flags it `Deferred | HasDefault`).
        if !e.has_body {
            m |= mods::ABSTRACT;
            if f.has(tags::GIVEN) && f.has(tags::HASDEFAULT) {
                m |= mods::DEFERRED;
            }
        }
        // A var's setter, as scalac and teq pickle it (`typer::setters`): an abstract var's
        // without a body, a concrete var's with the `()` dotty's `Memoize` fills in later, and a
        // var parameter's, concrete, without one (`PARAMsetter`).
        if e.tag == tags::DEFDEF && f.has(tags::FIELDACCESSOR) && f.has(tags::MUTABLE) && tasty.simple(e.name).map_or(false, |n| n.ends_with("_=")) {
            m |= mods::SETTER;
            if f.has(tags::PARAMSETTER) {
                m &= !mods::ABSTRACT;
            }
        }
        let is_enum_case = e.tag == tags::VALDEF && f.has(tags::ENUM) && f.has(tags::CASE);
        // An old-style abstract given (`given x: T`) is a def in the program, as in its pickle.
        let abstract_given_def = e.tag == tags::DEFDEF && !e.has_body && !f.has(tags::HASDEFAULT);
        // An export's stable forwarder of a given is a def of the program, as teq makes it
        // (`value_exports`), typed by its result, the given's singleton.
        let stable_forwarder = e.tag == tags::DEFDEF && f.has(tags::STABLE);
        let product_given = product && f.has(tags::GIVEN) && !is_enum_case && !abstract_given_def && !stable_forwarder;
        let kind = if product_given {
            SymKind::Given
        } else if is_enum_case {
            let case = self.syms.new_class(name, ClassKind::EnumCase, mods::FINAL | mods::CASE, Owner::Class(c), file_id, None, Span::default());
            self.loaded_mut().classes.insert(case, LClass { file, addr: e.addr, value_case: true });
            if product {
                if let Some(place) = self.loaded_mut().definition_place(file, e.addr) {
                    self.loaded_mut().product_class_places.insert(case, place);
                }
            }
            if let Some(en) = self.syms.class(c).companion.filter(|&en| self.syms.class(en).kind == ClassKind::Enum) {
                let ordinal = self.product_case_ordinal(c, e.addr).or_else(|| self.encoded_case_ordinal(file, e.addr, false)).unwrap_or(self.syms.class(en).children.len() as u32);
                self.syms.class_mut(en).children.push(case);
                self.syms.class_mut(case).ordinal = ordinal;
            }
            SymKind::EnumValue(case)
        } else if e.tag == tags::DEFDEF {
            SymKind::Def
        } else if f.has(tags::MUTABLE) {
            SymKind::Var
        } else {
            SymKind::Val
        };
        if f.has(tags::CASEACCESSOR) && self.syms.class(c).members.contains_key(&name) {
            return;
        }
        // An implicit class brings a conversion method and an object of its name: the method
        // is what the name means. Any other method and an object of its name are alternatives of
        // one name (`join_value_and_method`).
        let shadows_object = kind == SymKind::Def
            && m & mods::IMPLICIT != 0
            && self.syms.class(c).members.get(&name).map_or(false, |&o| matches!(self.syms.sym(o).kind, SymKind::Object(_)));
        if shadows_object {
            let mut info = self.syms.class_mut(c);
            let object = info.members.remove(&name);
            info.member_order.retain(|&m| Some(m) != object);
        }
        let sym = self.syms.new_sym(name, kind, m, Owner::Class(c), file_id, None, Span::default());
        if let Some((name, getter)) = super_member {
            self.syms.sym_mut(sym).mark_imported_super_accessor();
            let name = self.interner.intern(&name);
            self.loaded_mut().super_members.insert(sym, (name, getter));
        }
        // `@uncheckedOverride` marks it as an override for a class that inherits it (`RefChecks.isMarkedOverride`).
        self.syms.sym_mut(sym).unchecked_override = e.unchecked_override;
        // An abstract var is read through its getter (`typer::setters`).
        if kind == SymKind::Var && m & mods::ABSTRACT != 0 {
            self.syms.sym_mut(sym).needs_accessor = true;
        }
        if let SymKind::EnumValue(case) = kind {
            self.syms.class_mut(case).singleton = Some(sym);
        }
        // A default getter is a member by its name's kind, not its spelling.
        let default_getter = e.tag == tags::DEFDEF && matches!(tasty.names.get(tasty.source_name(e.name) as usize), Some(crate::tasty::TName::DefaultGetter(..)));
        if default_getter {
            self.syms.sym_mut(sym).default_getter = true;
            self.loaded_mut().default_getters.insert(sym, ());
        }
        if f.has(tags::SYNTHETIC) {
            self.loaded_mut().synthetic_members.insert(sym, ());
            self.syms.sym_mut(sym).synthetic = true;
        }
        if f.has(tags::EXPORTED) {
            self.loaded_mut().exported_members.insert(sym, ());
        }
        // A def its pickle marks stable, an export's forwarder of a stable member: a path.
        if f.has(tags::STABLE) && e.tag == tags::DEFDEF {
            self.syms.sym_mut(sym).stable = true;
        }
        // What scalac adds to a class that teq's model of the class has not as members: the
        // default getters. A var's setter (`mods::SETTER`) is a member of the model too.
        if product && e.tag == tags::DEFDEF {
            // And the accessors teq's writer gives a class for its inline bodies, and a case
            // companion's synthesized `apply`, a member the products keep (`Desugar.classDef`)
            // where the program's own companion has the constructor stand for it.
            let accessor = tasty.is_inline_accessor(e.name);
            let synthesized_apply = f.has(tags::SYNTHETIC) && tasty.simple(e.name) == Some("apply");
            if default_getter || accessor || synthesized_apply {
                self.loaded_mut().product_synthetics.insert(sym, ());
            }
        }
        if product_given && e.tag == tags::DEFDEF {
            let impl_class = self.syms.class(c).nested.get(&name).copied().filter(|&k| self.syms.class(k).kind == ClassKind::GivenImpl);
            self.syms.sym_mut(sym).impl_class = impl_class;
        }
        let conversion = f.has(tags::IMPLICIT) && e.tag == tags::DEFDEF && {
            let sig = Decoder::new(&tasty).def_sig(e.addr);
            matches!(sig.clauses.iter().find(|c| matches!(c, Clause::Terms(_))), Some(Clause::Terms(ps)) if !is_using_clause(ps))
        };
        self.loaded_mut().syms.insert(sym, LSym { file, addr: e.addr, conversion });
        if let Some(q) = e.access_within {
            self.enter_access_within(&tasty, sym, q, e.qualified_private);
        }
        self.loaded_mut().tables[file as usize].terms.insert(e.addr, sym);
        if e.js_annotated {
            let annots = self.loaded_js_annots(file, e);
            self.mark_js_member(sym, &annots);
            if let (Some(export), Owner::Class(c)) = (annots.member_export, self.syms.sym(sym).owner) {
                let own = self.syms.sym(sym).name;
                self.syms.js_export_names.insert(sym, export.unwrap_or(own));
                self.syms.class_mut(c).js_exports = true;
            }
        }
        if f.has(tags::EXTENSION) && e.tag == tags::DEFDEF {
            let mut decoder = Decoder::new(&tasty);
            let sig = decoder.def_sig(e.addr);
            let (ext_tparams, ext_clauses) = extension_shape(&tasty, &sig);
            let mut s = self.syms.sym_mut(sym);
            s.is_extension = true;
            s.ext_tparams = ext_tparams as u8;
            s.ext_clauses = ext_clauses as u8;
            let name = s.name;
            self.syms.class_mut(c).extensions.push(sym);
            self.syms.note_member_name(c, name);
        } else if !self.join_value_and_method(c, sym) {
            self.register_term(Owner::Class(c), sym);
        }
        if m & (mods::IMPLICIT | mods::GIVEN) != 0 {
            self.syms.class_mut(c).givens.push(sym);
        }
    }

    /// The Scala.js annotations of a jar's definition, as `js_annots` reads them from source.
    fn loaded_js_annots(&mut self, file: u32, e: &Entry) -> super::interop::JsAnnots {
        let tasty = self.tasty(file);
        let annots = Decoder::new(&tasty).annotations(e);
        let mut out = super::interop::JsAnnots::default();
        for a in annots {
            let TType::TypeRef(prefix, n) = &a.class else { continue };
            if !is_scalajs_path(&tasty, prefix) {
                continue;
            }
            let string = |this: &mut Self, arg: Option<&AnnotArg>| match arg {
                Some(AnnotArg::Str(s)) => Some(this.lname(&tasty, *s)),
                _ => None,
            };
            match tasty.simple(*n) {
                Some("native") => out.native = true,
                Some("JSType") => out.js_type = true,
                Some("JSGlobalScope") => out.global_scope = true,
                Some("JSBracketAccess") => out.bracket = true,
                Some("JSGlobal") => out.global = Some(string(self, a.args.first())),
                Some("JSName") => match a.args.first() {
                    Some(AnnotArg::Path(TType::TermRef(prefix, m))) if matches!(&**prefix, TType::TermRef(_, s) if tasty.simple(*s) == Some("Symbol")) => {
                        out.js_name = Some(self.lname(&tasty, *m));
                        out.js_symbol = true;
                    }
                    arg => out.js_name = string(self, arg),
                },
                Some("JSExportTopLevel") => out.export = string(self, a.args.first()),
                // `@JSExport` without its name: the argument is the default getter's call.
                Some("JSExport") => out.member_export = Some(string(self, a.args.first())),
                Some("JSImport") => {
                    let Some(module) = string(self, a.args.first()) else { continue };
                    let name = match a.args.get(1) {
                        Some(AnnotArg::Str(s)) => self.lname(&tasty, *s),
                        Some(AnnotArg::Path(TType::TermRef(_, m))) => match tasty.simple(*m) {
                            Some("Default") => self.interner.intern("default"),
                            Some("Namespace") => names::STAR,
                            _ => continue,
                        },
                        _ => continue,
                    };
                    out.import = Some((module, name));
                }
                _ => {}
            }
        }
        out
    }

    /// A jar's class, trait or object annotated `@js.native` is a native JS type bound where its
    /// annotations say, one annotated `@JSType` alone a JS-object class, as the namer marks
    /// them in source.
    fn mark_loaded_js_class(&mut self, file: u32, e: &Entry, c: ClassId, name: Name) {
        let annots = self.loaded_js_annots(file, e);
        if annots.native {
            let binding = self.js_class_binding(&annots, name);
            let mut info = self.syms.class_mut(c);
            info.js = JsKind::Native;
            info.js_binding = binding;
        } else if annots.js_type {
            self.syms.class_mut(c).js = JsKind::Object;
        }
    }

    fn is_plain_case_companion(&self, module: ClassId) -> bool {
        self.syms.class(module).companion.is_some_and(|c| {
            let info = self.syms.class(c);
            info.kind == ClassKind::Class && info.mods & mods::CASE != 0 && info.mods & mods::ABSTRACT == 0
        })
    }

    /// Enters the classes of a TASTy file that a search of the class path found, as a lookup
    /// of the file's name would, and completes them and the classes nested in them: the
    /// classes of the file.
    pub(in crate::typer) fn enter_found_file(&mut self, f: CpFile) -> Vec<ClassId> {
        let loaded = self.loaded.as_ref().unwrap();
        let entry = loaded.cp.entry_name(f);
        let dir = entry.rfind('/').map_or("", |at| &entry[..at]).to_string();
        let stem = loaded.cp.stem(f).to_string();
        let mut p = ROOT_PKG;
        for seg in dir.split('/').filter(|s| !s.is_empty()) {
            let name = self.interner.intern(&package_segment(seg));
            p = self.syms.sub_pkg(self.interner, p, name);
        }
        let Some(slot) = self.loaded.as_ref().and_then(|l| l.slot(p)) else { return Vec::new() };
        if stem == "package" || stem.ends_with("$package") {
            self.enter_pkg_objects(p);
        } else if !self.file_entered(f) {
            // A class that an earlier jar defines as well is that jar's.
            let first = self.loaded.as_ref().unwrap().pkg_names(slot).get(stem.as_str()).copied();
            if first != Some(f) {
                return Vec::new();
            }
            self.enter_file(f, p);
            self.enter_pkg_objects(p);
        }
        let Some(&file) = self.loaded.as_ref().unwrap().file_index.get(&f) else { return Vec::new() };
        let mut done: Vec<ClassId> = Vec::new();
        loop {
            let mut next: Vec<ClassId> = self.file_tables(file).classes.values().copied().filter(|c| !done.contains(c)).collect();
            if next.is_empty() {
                break;
            }
            next.sort_unstable();
            for c in next {
                done.push(c);
                self.complete_class(c);
            }
        }
        done.sort_unstable();
        done
    }

    /// Of a class read from a jar: whether it carries `@EnableReflectiveInstantiation`, and
    /// whether its primary constructor is hidden from a reflective lookup.
    pub(in crate::typer) fn loaded_reflect_info(&mut self, c: ClassId) -> (bool, bool) {
        let Some(lc) = self.loaded.as_ref().and_then(|l| l.classes.get(&c).copied()) else { return (false, false) };
        if lc.value_case {
            return (false, false);
        }
        let tasty = self.tasty(lc.file);
        let sig = Decoder::new(&tasty).class_sig(lc.addr);
        let annotated = sig.mods.annots.iter().any(|a| is_reflect_annotation(&tasty, a));
        let hidden = sig.ctor.as_ref().map_or(false, |k| ctor_hidden(&k.mods));
        (annotated, hidden)
    }

    /// Of a class read from TASTy: the meta annotations of `scala.annotation.meta` it carries
    /// (`meta_annotation`), which say the symbols an annotation of the class goes on.
    pub(crate) fn loaded_meta_annotations(&mut self, c: ClassId) -> Option<u8> {
        let lc = self.loaded.as_ref().and_then(|l| l.classes.get(&c).copied())?;
        if lc.value_case {
            return Some(0);
        }
        let tasty = self.tasty(lc.file);
        let sig = Decoder::new(&tasty).class_sig(lc.addr);
        let mut bits = 0;
        for a in &sig.mods.annots {
            let TType::TypeRef(prefix, n) = a else { continue };
            let mut pkg = String::new();
            if write_path(&tasty, prefix, &mut pkg) && pkg == "scala.annotation.meta" {
                bits |= tasty.simple(*n).map_or(0, meta_annotation);
            }
        }
        Some(bits)
    }

    /// Whether a secondary constructor of a jar's class is hidden from a reflective lookup.
    pub(in crate::typer) fn loaded_ctor_hidden(&mut self, s: SymId) -> bool {
        let Some(ls) = self.loaded.as_ref().and_then(|l| l.syms.get(&s).copied()) else { return false };
        let tasty = self.tasty(ls.file);
        let sig = Decoder::new(&tasty).def_sig(ls.addr);
        ctor_hidden(&sig.mods)
    }

    /// A secondary constructor of a loaded class: an alternative of the constructor, whose
    /// signature is read when it is first tried.
    fn enter_loaded_secondary_ctor(&mut self, c: ClassId, file: u32, e: &Entry) {
        let file_id = self.syms.class(c).file;
        let m = entry_mods(e);
        let sym = self.syms.new_sym(names::INIT, SymKind::Def, m, Owner::Class(c), file_id, None, Span::default());
        self.loaded_mut().syms.insert(sym, LSym { file, addr: e.addr, conversion: false });
        self.loaded_mut().tables[file as usize].terms.insert(e.addr, sym);
        // Its qualifier, kept as a member's is: what a creation asks (`Worker::creation_accessible`).
        if let Some(q) = e.access_within.clone() {
            let tasty = self.tasty(file);
            self.enter_access_within(&tasty, sym, q, e.qualified_private);
        }
        self.syms.class_mut(c).ctors.push(sym);
        self.ensure_primary_ctor(c);
    }

    /// A val next to a method of its name (`val start: Int` with `def start(i: Int)` in
    /// `Regex.Match`), which the library may have: they become alternatives of one name. An object
    /// is such a value (dotty's module val): scalacheck's `Seed` holds the companion of its private
    /// `case class apply` beside `def apply(s: Long)`, which its bodies select as `Seed.apply.apply`.
    fn join_value_and_method(&mut self, c: ClassId, sym: SymId) -> bool {
        let name = self.syms.sym(sym).name;
        let Some(&old) = self.syms.class(c).members.get(&name) else { return false };
        // A given without parameters is a (lazy) val, the implementation of a deferred given
        // beside a method of its name included; an object is one too (dotty's module val).
        let is_value = |t: &mut Self, s: SymId| match t.syms.sym(s).kind {
            SymKind::Val | SymKind::Var | SymKind::Object(_) => true,
            SymKind::Given => t.loaded_sig(s).is_some_and(|sig| sig.tparams.is_empty() && sig.clauses.is_empty()),
            _ => false,
        };
        let is_method = |t: &Self, s: SymId| matches!(t.syms.sym(s).kind, SymKind::Def | SymKind::Overloaded(_));
        if !((is_method(self, sym) && is_value(self, old)) || (is_method(self, old) && is_value(self, sym))) {
            return false;
        }
        if let SymKind::Overloaded(i) = self.syms.sym(old).kind {
            self.syms.overloads[i as usize].1.push(sym);
            self.syms.sym_mut(sym).alternative = true;
        } else {
            let set = self.syms.new_overloaded(old, Owner::Class(c), vec![old, sym]);
            self.syms.class_mut(c).members.insert(name, set);
        }
        self.syms.class_mut(c).member_order.push(sym);
        self.syms.note_member_name(c, name);
        true
    }

    // ---- signatures ----

    pub(super) fn loaded_sig(&mut self, sym: SymId) -> Option<Arc<MethodSig>> {
        let outer = self.sig_bound_names.replace(Vec::new());
        let sig = self.loaded_sig_reading(sym);
        self.sig_bound_names = outer;
        sig
    }

    /// The name the pickle gave the class `ty` erases to, where its decoding since `mark` bound a
    /// library name to that std class (`sig_bound_names`), kept for the position `key`.
    fn note_declared_name(&mut self, key: SymId, mark: usize, ty: TypeId) {
        if self.sig_bound_names.as_ref().map_or(true, |b| b.len() <= mark) {
            return;
        }
        let Some(c) = self.class_of(ty) else { return };
        let found = self.sig_bound_names.as_ref().and_then(|b| b[mark..].iter().find(|&&(k, _, _)| k == c).copied());
        if let Some(found) = found {
            self.loaded_mut().declared_names.insert(key, found);
        }
    }

    fn loaded_sig_reading(&mut self, sym: SymId) -> Option<Arc<MethodSig>> {
        let Some(ls) = self.loaded.as_ref()?.syms.get(&sym).copied() else { return self.java_sig(sym) };
        self.loaded_mut().signatures_decoded += 1;
        let tasty = self.tasty(ls.file);
        let mut decoder = Decoder::new(&tasty);
        let sig = decoder.def_sig(ls.addr);
        // Another module's class was compiled by teq, whose class files name a method by its
        // Scala name whatever its `@targetName` says.
        let product = self.loaded.as_ref().map_or(false, |l| l.cp.is_products(l.file(ls.file).cp));
        if sig.mods.volatile {
            self.loaded_mut().volatile.insert(sym, ());
        }
        if let Some(n) = sig.mods.target_name.filter(|_| product) {
            let name = self.lname(&tasty, n);
            self.loaded_mut().product_target_names.insert(sym, name);
        }
        if let Some(n) = sig.mods.target_name.filter(|_| !product) {
            let name = self.lname(&tasty, n);
            self.loaded_mut().target_names.insert(sym, name);
        } else if tasty.is_inline_accessor(sig.name) {
            // The accessor of a private member with an expanded name is `inline$q$$m` in TASTy
            // and `q$$inline$m` in the class file, the qualifier mangled first.
            let text = tasty.name(tasty.source_name(sig.name));
            if let Some((qualifier, member)) = text.strip_prefix("inline$").and_then(|rest| rest.split_once("$$")) {
                let binary = self.interner.intern(&format!("{}$$inline${}", qualifier, member));
                self.loaded_mut().target_names.insert(sym, binary);
            }
        }
        let mut cx = MapCx::new(ls.file);
        let file_id = self.syms.sym(sym).file;
        if sig.tag == tags::VALDEF {
            let ty = self.map_type(&mut cx, &sig.ret);
            return Some(Arc::new(MethodSig::value(self.types.unannotated(ty))));
        }
        let is_extension = self.syms.sym(sym).is_extension;
        let name_text = tasty.name(tasty.source_name(sig.name));
        let mut clauses = sig.clauses.clone();
        if is_extension && name_text.ends_with(':') {
            let explicit: Vec<usize> = clauses
                .iter()
                .enumerate()
                .filter(|(_, c)| matches!(c, Clause::Terms(ps) if !is_using_clause(ps)))
                .map(|(i, _)| i)
                .collect();
            // dotty swaps the receiver's clause with the method's first alone, which then
            // stand next to each other (`rightAssocParams`); a using clause between them is the
            // method's first, which kept the order.
            if let [first, second, ..] = explicit[..] {
                if second == first + 1 {
                    clauses.swap(first, second);
                }
            }
        }
        let mut tparams: Vec<TParamId> = Vec::new();
        let mut pending_bounds: Vec<(usize, TParamId, TType)> = Vec::new();
        // A secondary constructor is pickled with a copy of the class's type parameters, which
        // it means: its parameters and body are typed under the class's.
        let class_tparams: Vec<TParamId> = match self.syms.sym(sym).owner {
            Owner::Class(c) if self.syms.sym(sym).name == names::INIT => self.syms.class(c).tparams.to_vec(),
            _ => Vec::new(),
        };
        for (ci, clause) in clauses.iter().enumerate() {
            if let Clause::Types(ps) = clause {
                for (i, tp) in ps.iter().enumerate() {
                    if let Some(&own) = class_tparams.get(i) {
                        self.loaded_mut().tables[ls.file as usize].tparams.insert(tp.addr, own);
                        continue;
                    }
                    let n = self.lname(&tasty, tp.name);
                    let id = self.syms.new_tparam(n, 0);
                    self.syms.tparams[id.idx()].arity = types::hk_arity(&tp.info);
                    self.loaded_mut().tables[ls.file as usize].tparams.insert(tp.addr, id);
                    tparams.push(id);
                    pending_bounds.push((ci, id, tp.info.clone()));
                }
            }
        }
        if !class_tparams.is_empty() {
            tparams = class_tparams.clone();
        }
        // A clause of type parameters is bounded where it stands, after the term clauses before
        // it, whose parameters its bounds may name (an extension's `[Elems <:
        // p.MirroredElemTypes]` after its receiver `p`, `Mirror.fromProductTyped`).
        let mut bounds = pending_bounds.into_iter().peekable();
        let mut out = Vec::with_capacity(clauses.len());
        for (ci, clause) in clauses.iter().enumerate() {
            while let Some((_, id, info)) = bounds.next_if(|&(c, _, _)| c <= ci) {
                self.set_tparam_bounds(&mut cx, id, &info);
            }
            let Clause::Terms(ps) = clause else { continue };
            let is_using = is_using_clause(ps);
            let mut cs = ClauseSig { params: Vec::with_capacity(ps.len()), is_using, is_implicit: is_implicit_clause(ps) };
            for p in ps {
                let name = self.lname(&tasty, p.name);
                let mark = self.sig_bound_names.as_ref().map_or(0, Vec::len);
                let ((ty, by_name, repeated), declared) = {
                    let mut shape = (false, false);
                    let (ty, declared) = self.map_declared(&mut cx, &p.ty, |w, cx| {
                        let (ty, by_name, repeated) = w.map_param_type(cx, &p.ty);
                        shape = (by_name, repeated);
                        ty
                    });
                    ((ty, shape.0, shape.1), if shape.1 { crate::tir::NO_TYPE } else { declared })
                };
                let local_ty = if repeated {
                    match self.seq_class() {
                        Some(seq) => self.applied_class(seq, &[ty]),
                        None => ERROR,
                    }
                } else {
                    ty
                };
                // A parameter of a using clause is a given inside the body, and what a body
                // passes to another using clause.
                let pm = if is_using { mods::IMPLICIT } else { 0 };
                let psym = self.syms.new_sym(name, SymKind::Param, pm, Owner::Local, file_id, None, Span::default());
                {
                    let local_ty = self.types.unannotated(local_ty);
                    let mut s = self.syms.sym_mut(psym);
                    s.sig = Some(Arc::new(MethodSig { declared, ..MethodSig::value(local_ty) }));
                    s.state().set(Completion::Done);
                    s.by_name = by_name;
                }
                if is_context_bound_name(&tasty, p.name) {
                    self.syms.context_bounds.insert(psym, ());
                }
                self.loaded_mut().tables[ls.file as usize].terms.insert(p.addr, psym);
                if let Some(text) = p.implicit_not_found.and_then(|n| tasty.simple(n).map(str::to_string)) {
                    self.loaded_mut().param_not_found.insert(psym, text);
                }
                if !by_name && !repeated {
                    self.note_declared_name(psym, mark, ty);
                }
                cs.params.push(ParamSig { name, ty, by_name, repeated, has_default: p.flags.has(tags::HASDEFAULT), sym: psym });
            }
            out.push(cs);
        }
        let mut declared = crate::tir::NO_TYPE;
        let ret = match self.syms.sym(sym).owner {
            // A constructor is pickled with the class's type parameters and a `Unit` result.
            Owner::Class(c) if self.syms.sym(sym).name == names::INIT => {
                let args: Vec<TypeId> = self.syms.class(c).tparams.clone().iter().map(|&p| self.types.param(p)).collect();
                self.types.class(c, &args)
            }
            _ => {
                let mark = self.sig_bound_names.as_ref().map_or(0, Vec::len);
                let (ret, view) = self.map_declared(&mut cx, &sig.ret, |w, cx| w.map_type(cx, &sig.ret));
                self.note_declared_name(sym, mark, ret);
                declared = view;
                // A method of no parameters is no application's: its reference is the `TermRef`,
                // which carries no annotation of its result.
                if out.is_empty() { self.types.unannotated(ret) } else { ret }
            }
        };
        // A given object of another module's products as teq types the program's (the namer's
        // `DefKind::Given`): its result is the type the given was declared with, the class's last
        // parent, where the pickle's is the module class. A given class's def answers the class,
        // as the pickle has it (`Desugar.classDef`'s wrapper `def t(using ..): t`).
        let given_object = tparams.is_empty() && out.iter().all(|c| c.params.is_empty());
        let ret = match self.syms.sym(sym).impl_class.filter(|_| product && given_object && self.syms.sym(sym).kind == SymKind::Given) {
            Some(k) => self.given_class_declared(k, &tparams).unwrap_or(ret),
            None => ret,
        };
        Some(Arc::new(MethodSig { tparams, clauses: out, ret, declared }))
    }

    /// The type a product's given class `k` was declared with, its last parent, its own type
    /// parameters those of its def, `tparams`.
    fn given_class_declared(&mut self, k: ClassId, tparams: &[TParamId]) -> Option<TypeId> {
        self.complete_class(k);
        let info = self.syms.class(k);
        let declared = *info.parents.last()?;
        let own = info.tparams.to_vec();
        if own.len() != tparams.len() {
            return None;
        }
        let subst: Subst = own.into_iter().zip(tparams.iter().map(|&p| self.types.param(p))).collect();
        Some(self.types.subst(declared, &subst))
    }

    /// The type of a parameter with its by-name and repeated markers taken off; `=> T*` is
    /// both, a sequence of the arguments passed by name.
    fn map_param_type(&mut self, cx: &mut MapCx, t: &TType) -> (TypeId, bool, bool) {
        match t {
            TType::ByName(inner) => match types::repeated_element(&self.tasty(cx.file), inner) {
                Some(elem) => (self.map_type(cx, elem), true, true),
                None => (self.map_type(cx, inner), true, false),
            },
            other => match types::repeated_element(&self.tasty(cx.file), other) {
                Some(elem) => (self.map_type(cx, elem), false, true),
                None => (self.map_type(cx, other), false, false),
            },
        }
    }

    /// Whether a library alias's right-hand side is a match type.
    pub(super) fn loaded_alias_is_match(&self, a: AliasId) -> bool {
        let Some(la) = self.loaded.as_ref().and_then(|l| l.aliases.get(&a).copied()) else { return false };
        let tasty = self.tasty(la.file);
        let sig = Decoder::new(&tasty).type_def_sig(la.addr);
        match &sig.rhs {
            TType::Match { .. } => true,
            TType::Lambda { result, .. } => matches!(&**result, TType::Match { .. } | TType::Lambda { kind: crate::tasty::tree::LambdaKind::Type, .. }),
            _ => false,
        }
    }

    /// A pickled alias's right-hand side with its declared view (`AliasInfo::declared_rhs`): the
    /// view `map_declared` gives, or the right-hand side itself where it is a `*:` chain, which a
    /// use of the alias makes its tuple class.
    fn map_declared_rhs(&mut self, cx: &mut MapCx, t: &TType) -> (TypeId, TypeId) {
        let (rhs, view) = self.map_declared(cx, t, |w, cx| w.map_type_ctor(cx, t));
        let chain = |w: &Self, t: TypeId| matches!(w.types.get(t), Type::Class(c, _) if Some(c) == w.b.cons_tuple);
        (rhs, if view != crate::tir::NO_TYPE { view } else if chain(self, rhs) { rhs } else { crate::tir::NO_TYPE })
    }

    pub(super) fn complete_loaded_alias(&mut self, a: AliasId) {
        let Some(la) = self.loaded.as_ref().and_then(|l| l.aliases.get(&a).copied()) else {
            self.syms.alias(a).state().set(Completion::Done);
            return;
        };
        let tasty = self.tasty(la.file);
        let mut decoder = Decoder::new(&tasty);
        let sig = decoder.type_def_sig(la.addr);
        let mut cx = MapCx::new(la.file);
        let mut declared_rhs = crate::tir::NO_TYPE;
        let (ids, rhs, bounds) = match &sig.rhs {
            TType::Lambda { kind: crate::tasty::tree::LambdaKind::Type, params, result, .. } => {
                let ids: Vec<TParamId> = params
                    .iter()
                    .map(|p| {
                        let n = self.lname(&tasty, p.name);
                        let id = self.syms.new_tparam(n, variance_of(p.flags));
                        self.syms.tparams[id.idx()].arity = types::hk_arity(&p.info);
                        self.loaded_mut().tables[la.file as usize].tparams.insert(p.addr, id);
                        id
                    })
                    .collect();
                for (p, &id) in params.iter().zip(&ids) {
                    self.set_tparam_bounds(&mut cx, id, &p.info);
                }
                // A match type names the alias itself in its cases, by these parameters.
                self.syms.aliases[a.idx()].tparams = ids.clone();
                match &**result {
                    TType::Bounds(..) => {
                        let bounds = (self.map_bound(&mut cx, &sig.rhs, false), self.map_bound(&mut cx, &sig.rhs, true));
                        (ids, ERROR, Some(bounds))
                    }
                    _ => {
                        let (rhs, declared) = self.map_declared_rhs(&mut cx, result);
                        declared_rhs = declared;
                        (ids, rhs, None)
                    }
                }
            }
            TType::Bounds(lo, hi) => {
                let (upper, declared) = self.map_declared(&mut cx, hi, |w, cx| w.map_bound(cx, hi, true));
                declared_rhs = declared;
                let bounds = (self.map_bound(&mut cx, lo, false), upper);
                (Vec::new(), ERROR, Some(bounds))
            }
            other => {
                let (rhs, declared) = self.map_declared_rhs(&mut cx, other);
                declared_rhs = declared;
                (Vec::new(), rhs, None)
            }
        };
        // The right side as the pickle names it, which the mapped Scala type no longer tells.
        let js = match &sig.rhs {
            TType::Lambda { result, .. } => self.names_js_type(&mut cx, result),
            TType::Bounds(..) => false,
            other => self.names_js_type(&mut cx, other),
        };
        let mut info = self.syms.alias_mut(a);
        info.tparams = ids;
        info.rhs = rhs;
        info.bounds = bounds;
        info.js = js;
        info.declared_rhs = declared_rhs;
        info.state().set(Completion::Done);
    }

    /// The Scala classes of the jars are compiled from their TASTy (`compile.rs`); a Java class
    /// that the std's platform layer does not define has no implementation on JavaScript.
    pub fn report_reached_library(&mut self, reach: &crate::emit::reach::Reach) {
        let Some(loaded) = &self.loaded else { return };
        // Each reached definition: its file, its words, and for a class its kind and full name once (a Java source's
        // class is named so: `object p.J`).
        let mut java_reached: Vec<(FileId, String, Option<String>)> = Vec::new();
        // The JVM target calls Java classes as the jars and the JDK hold them.
        let java = !self.jvm;
        for &s in &reach.asked {
            if java && loaded.java.syms.contains_key(&s) {
                let info = self.syms.sym(s);
                let owner = match info.owner {
                    Owner::Class(c) => format!(" of {}", self.class_path(c)),
                    _ => String::new(),
                };
                java_reached.push((info.file, format!("{}{}", self.member_description(s, None), owner), None));
            }
        }
        // A class of the platform layer that absorbed the JDK's members is implemented; a class
        // that stands in for a Java one is not.
        for (&c, _) in loaded.java.classes.iter().filter(|_| java) {
            let info = self.syms.class(c);
            if reach.classes.get(c.idx()).copied().unwrap_or(false) && info.kind != ClassKind::Builtin && info.def.is_none() {
                let (file, name) = (info.file, self.name_str(info.name));
                let (described, path) = (self.class_description(c), self.class_path(c));
                let kind = described.strip_suffix(name.as_str()).map_or(described.as_str(), str::trim_end).to_string();
                java_reached.push((file, format!("{} {}", described, path), Some(format!("{} {}", kind, path))));
            }
        }
        java_reached.sort_by(|a, b| a.1.cmp(&b.1));
        java_reached.dedup();
        for (file, what, class) in java_reached {
            // A Java source's class or member: its body is javac's, which JavaScript does not have.
            let msg = if self.source(file).path.ends_with(".java") {
                let source = &self.source(file).path;
                match class {
                    Some(class) => format!("not supported on JavaScript: {} of the Java source {}, whose body JavaScript does not have", class, source),
                    None => format!("not supported on JavaScript: {} (a member of the Java source {}, whose body JavaScript does not have)", what, source),
                }
            } else {
                format!("not supported on JavaScript: {} (a Java definition without an implementation in the std's platform layer)", what)
            };
            self.diags.error_by(crate::source::Group::Own, file, Span::default(), msg);
        }
    }

    /// Reports a type of an unsupported shape met at a use site.
    pub fn report_blocked_type(&mut self, t: TypeId, span: Span) {
        if let Some(b) = types::first_blocked(&self.types, t) {
            let msg = format!("not supported yet: {}", self.types.blocked_description(b));
            self.error_by(crate::source::Group::Own, span, msg);
        }
    }

    /// Reports a member whose signature holds a type of an unsupported shape, at its use site.
    pub fn report_blocked_sig(&mut self, sym: SymId, span: Span) -> bool {
        let Some(b) = self.blocked_in_sig(sym) else { return false };
        let description = self.types.blocked_description(b).to_string();
        let msg = format!("not supported yet: {}", description);
        self.error_by(crate::source::Group::Own, span, msg);
        true
    }

    /// The first type of an unsupported shape in the signature of `sym`.
    pub fn blocked_in_sig(&mut self, sym: SymId) -> Option<BlockedId> {
        let sig = self.syms.sym(sym).info.sig.as_deref()?;
        let mut found: Option<BlockedId> = None;
        let mut visit = |t: TypeId, types: &TypeStore| {
            if found.is_none() {
                found = types::first_blocked(types, t);
            }
        };
        visit(sig.ret, &self.types);
        for c in &sig.clauses {
            for p in &c.params {
                visit(p.ty, &self.types);
            }
        }
        for &tp in &sig.tparams {
            let info = self.syms.tparam(tp);
            visit(info.upper, &self.types);
            visit(info.lower, &self.types);
        }
        found
    }
}

/// `teq tasty --load`: enters every class of the jars, completes each and decodes every
/// member signature, so that a decoder or mapping defect shows on the whole jar rather than
/// on the program that happens to reach it.
pub fn load_everything(paths: &[String]) -> Result<String, String> {
    let start = std::time::Instant::now();
    with_everything_loaded(paths, |typer| {
        let elapsed = start.elapsed();
        let errors = typer.diags.error_count();
        let mut out = format!("{} classes, {} symbols, {} errors in {:?}\n", typer.syms.classes.len(), typer.syms.syms.len(), errors, elapsed);
        let mut report = crate::report::Report::default();
        typer.loaded.as_ref().unwrap().report(&mut report, |c| typer.class_path(c));
        out.push_str(&report.render());
        if errors > 0 {
            out.push('\n');
            out.push_str(&typer.diags.render(typer.files.as_slice()));
        }
        out
    })
}

impl<'a> Worker<'a> {
    /// The objects of the class path's product directories, each with its directory, every file
    /// of them entered first: what `TEQ_PRODUCT_INITS` derives the directories' `inits` over.
    pub fn product_objects(&mut self) -> Vec<(String, ClassId)> {
        let Some(loaded) = self.loaded.as_ref() else { return Vec::new() };
        let n = loaded.cp.packages.len();
        for slot in 0..n {
            let (path, files) = {
                let l = self.loaded.as_ref().unwrap();
                let files: Vec<CpFile> = l.cp.packages[slot].files.iter().copied().filter(|&f| l.cp.is_products(f)).collect();
                (l.cp.packages[slot].path.clone(), files)
            };
            if files.is_empty() {
                continue;
            }
            let mut p = ROOT_PKG;
            for seg in path.split('/').filter(|s| !s.is_empty()) {
                let name = self.interner.intern(&package_segment(seg));
                p = self.syms.sub_pkg(self.interner, p, name);
            }
            for f in files {
                if self.file_entered(f) {
                    continue;
                }
                let stem = self.loaded.as_ref().unwrap().cp.stem(f).to_string();
                if stem == "package" || stem.ends_with("$package") {
                    self.enter_package_object(f, p);
                } else {
                    self.enter_file(f, p);
                }
            }
        }
        let loaded = self.loaded.as_ref().unwrap();
        let mut out: Vec<(String, ClassId)> = loaded
            .classes
            .iter()
            .filter(|(&c, _)| loaded.is_product_class(c) && !loaded.is_synthetic_product_class(c) && self.syms.class(c).kind == ClassKind::Object)
            .map(|(&c, lc)| (loaded.cp.paths[loaded.file(lc.file).cp.jar as usize].clone(), c))
            .collect();
        out.sort();
        out
    }
}

/// The index of the source of `key` and `token` among a product's sources, entered if new.
fn source_index(sources: &SlabVec<(String, u64)>, by_token: &mut FxMap<u64, Vec<u32>>, key: &str, token: u64) -> u32 {
    let same = by_token.entry(token).or_default();
    if let Some(&i) = same.iter().find(|&&i| sources[i as usize].0 == key) {
        return i;
    }
    sources.push((key.to_string(), token));
    same.push(sources.len() as u32 - 1);
    sources.len() as u32 - 1
}

impl Loaded {
    /// The index of a product's source of `key` and `token`, entered if new.
    pub fn product_source_index(&mut self, key: &str, token: u64) -> u32 {
        source_index(&self.product_sources, &mut self.product_sources_by_token, key, token)
    }

    /// Records the source of a product's method an expansion replayed expands, from the place
    /// its record gives (kind 8): the source of `tasty_file`'s origins or one they name.
    pub fn note_callee_source(&mut self, callee: SymId, tasty_file: u32, at: crate::tasty::origins::Place) {
        let Loaded { files, product_sources, product_sources_by_token, product_callee_sources, .. } = self;
        let crate::tasty::origins::Found::Read(o) = &files[tasty_file as usize].provenance else { return };
        let (key, token) = match at.0 {
            0 => (o.key.as_str(), o.token),
            r => match o.sources.get(r as usize - 1) {
                Some((key, token)) => (key.as_str(), *token),
                None => return,
            },
        };
        let s = source_index(product_sources, product_sources_by_token, key, token);
        product_callee_sources.insert(callee, s);
    }

    /// The source and offset of the definition at `addr` of the product file `tasty_file`, its
    /// point (kind 1).
    pub fn definition_place(&mut self, tasty_file: u32, addr: Addr) -> Option<(u32, u32)> {
        let Loaded { files, product_sources, product_sources_by_token, .. } = self;
        let crate::tasty::origins::Found::Read(o) = &files[tasty_file as usize].provenance else { return None };
        let i = o.definitions.binary_search_by_key(&addr, |&(a, _)| a).ok()?;
        let own = source_index(product_sources, product_sources_by_token, &o.key, o.token);
        Some((own, o.definitions[i].1))
    }

    /// Places the definition `d` of the pseudo file `file` where the tree at `addr` of the
    /// product file `tasty_file` stands, its point.
    pub fn place_def_at(&mut self, file: FileId, d: crate::ast::DefId, tasty_file: u32, addr: Addr) {
        let Loaded { files, product_sources, product_sources_by_token, product_places, .. } = self;
        let crate::tasty::origins::Found::Read(o) = &files[tasty_file as usize].provenance else { return };
        let Ok(i) = o.definitions.binary_search_by_key(&addr, |&(a, _)| a) else { return };
        let own = source_index(product_sources, product_sources_by_token, &o.key, o.token);
        product_places.replace((file, d), ProductPlace { source: own, offset: o.definitions[i].1, name: None });
    }

    /// Places the definitions of a class converted from the product file `tasty_file` into the
    /// pseudo file `file`, each by its tree's address in the file's origins: an anonymous
    /// class by its kind 2 record, a named local class by its kind 4 record, any other
    /// definition by its point (kind 1), the offset the compiler orders and names a definition
    /// by (`SymInfo::span`, `ClassInfo::span`). A pickle without the origins places nothing.
    pub fn place_product_defs(&mut self, file: FileId, tasty_file: u32, defs: &[(crate::ast::DefId, Addr)]) {
        use crate::tasty::origins::{self, ClassOrigin, Found};
        let Loaded { files, product_sources, product_sources_by_token, product_places, product_files, product_def_trees, .. } = self;
        let Found::Read(o) = &files[tasty_file as usize].provenance else { return };
        product_def_trees.extend(defs.iter().map(|&(d, addr)| ((file, d), (tasty_file, addr))));
        let mut source_of = |key: &str, token: u64| source_index(product_sources, product_sources_by_token, key, token);
        let own = source_of(&o.key, o.token);
        product_files.insert(file, own);
        for &(d, addr) in defs {
            let place = match o.classes.binary_search_by_key(&addr, |&(a, _)| a) {
                Ok(i) => {
                    let origin = &o.classes[i].1;
                    let (at, name) = match origin {
                        ClassOrigin::Anonymous { at, .. } => (*at, origins::class_name(o, origin, "")),
                        ClassOrigin::Local { at } => (*at, None),
                    };
                    let source = match at.0 {
                        0 => Some(own),
                        r => o.sources.get(r as usize - 1).map(|(key, token)| source_of(key, *token)),
                    };
                    source.map(|s| ProductPlace { source: s, offset: at.1, name })
                }
                Err(_) => o.definitions.binary_search_by_key(&addr, |&(a, _)| a).ok().map(|i| ProductPlace { source: own, offset: o.definitions[i].1, name: None }),
            };
            if let Some(p) = place {
                product_places.replace((file, d), p);
            }
        }
    }
}

/// A typer over the jars alone with every class entered and completed and every signature
/// decoded, handed to `f` for a report.
pub fn with_everything_loaded(paths: &[String], f: impl FnOnce(&mut Worker) -> String) -> Result<String, String> {
    use crate::ast::{Ast, Asts};
    use crate::source::{SourceFile, Sources};
    let mut interner = crate::intern::Interner::new();
    let mut files: Vec<SourceFile> =
        paths.iter().map(|p| SourceFile { path: p.clone(), text: String::new(), is_std: true, key: crate::file_name(p).to_string() }).collect();
    files.push(SourceFile { path: "<jdk>".to_string(), text: String::new(), is_std: true, key: "<jdk>".to_string() });
    let asts = Asts::new(files.iter().map(|_| Ast::new(0)).collect());
    let sources = Sources::new(files);
    let mut typer = Worker::new(&asts, &sources, &mut interner);
    let cp = Classpath::open(paths, None, None)?;
    let jar_files: Vec<FileId> = (0..paths.len()).map(|i| FileId(i as u32)).collect();
    typer.set_classpath(cp, jar_files, FileId(paths.len() as u32), None, crate::StdMode::ScalaLibrary);
    typer.env.file = FileId(0);
    let n = typer.loaded.as_ref().unwrap().cp.packages.len();
    for slot in 0..n {
        let (path, mut files) = {
            let l = typer.loaded.as_ref().unwrap();
            (l.cp.packages[slot].path.clone(), l.cp.packages[slot].files.clone())
        };
        let classes = typer.loaded.as_ref().unwrap().cp.packages[slot].classes.clone();
        for f in classes {
            let cp = &mut typer.loaded_mut().cp;
            if cp.is_scala2(f) && !cp.stem(f).contains('$') && cp.class_file(f).map_or(false, |cf| cf.scala_sig.is_some()) {
                files.push(f);
            }
        }
        let mut p = ROOT_PKG;
        for seg in path.split('/').filter(|s| !s.is_empty()) {
            let name = typer.interner.intern(&package_segment(seg));
            p = typer.syms.sub_pkg(typer.interner, p, name);
        }
        let mut seen = std::collections::HashSet::new();
        for f in files {
            let stem = typer.loaded.as_ref().unwrap().cp.stem(f).to_string();
            if !seen.insert(stem.clone()) {
                continue;
            }
            if stem == "package" || stem.ends_with("$package") {
                typer.enter_package_object(f, p);
            } else if !typer.file_entered(f) {
                typer.enter_file(f, p);
            }
        }
    }
    let mut done = 0;
    while done < typer.syms.classes.len() {
        let c = ClassId(done as u32);
        typer.complete_class(c);
        done += 1;
    }
    let mut sig_done = 0;
    while sig_done < typer.syms.syms.len() {
        let s = SymId(sig_done as u32);
        if typer.loaded.as_ref().unwrap().syms.contains_key(&s) {
            typer.sig_of(s);
        }
        sig_done += 1;
    }
    Ok(f(&mut typer))
}

/// How many leading type parameters and parameter clauses of an extension method belong to
/// the extension: the receiver's clause and the using clauses right after it.
fn extension_shape(tasty: &TastyFile, sig: &DefSig) -> (usize, usize) {
    let right_assoc = tasty.name(tasty.source_name(sig.name)).ends_with(':');
    let mut clauses: Vec<&Clause> = sig.clauses.iter().collect();
    if right_assoc {
        let explicit: Vec<usize> =
            clauses.iter().enumerate().filter(|(_, c)| matches!(c, Clause::Terms(ps) if !is_using_clause(ps))).map(|(i, _)| i).collect();
        if let [first, second, ..] = explicit[..] {
            if second == first + 1 {
                clauses.swap(first, second);
            }
        }
    }
    let mut tparams = 0;
    let mut term_clauses = 0;
    let mut seen_receiver = false;
    for c in clauses {
        match c {
            Clause::Types(ps) if !seen_receiver => tparams += ps.len(),
            Clause::Types(_) => break,
            // A using clause before the receiver (`extension (using q: Quotes)(self: q.reflect.Term)`)
            // is the extension's, and the receiver is the first clause that is not one.
            Clause::Terms(ps) => {
                let using = is_using_clause(ps);
                if seen_receiver && !using {
                    break;
                }
                term_clauses += 1;
                seen_receiver |= !using;
            }
        }
    }
    (tparams, term_clauses)
}

impl<'a> Worker<'a> {
}

/// A package's name from its directory's: a symbolic package is stored encoded (`$plus` for
/// `+`), as scalac writes it and reads it back.
fn package_segment(seg: &str) -> std::borrow::Cow<'_, str> {
    if seg.contains('$') {
        std::borrow::Cow::Owned(crate::jvm::names::decode(seg))
    } else {
        std::borrow::Cow::Borrowed(seg)
    }
}

/// The member a super accessor `super$a$b$C$$m` calls: `m`.
fn super_accessor_member(tasty: &TastyFile, n: crate::tasty::NameRef) -> Option<(String, Option<u32>)> {
    let crate::tasty::TName::SuperAccessor(u) = tasty.names.get(n as usize)? else { return None };
    match tasty.names.get(*u as usize)? {
        crate::tasty::TName::Expanded(..) => {}
        crate::tasty::TName::DefaultGetter(e, _) if matches!(tasty.names.get(*e as usize), Some(crate::tasty::TName::Expanded(..))) => {}
        _ => return None,
    }
    Some(unexpanded_super_member(tasty, *u))
}

fn unexpanded_super_member(tasty: &TastyFile, name: crate::tasty::NameRef) -> (String, Option<u32>) {
    let member = |u: crate::tasty::NameRef| match tasty.names.get(u as usize) {
        Some(crate::tasty::TName::Expanded(_, m)) => tasty.name(*m),
        _ => tasty.name(u),
    };
    match tasty.names.get(name as usize) {
        // `super$T$$m$default$N`: the getter of the member's parameter `N - 1`.
        Some(crate::tasty::TName::DefaultGetter(e, index)) => (member(*e), Some(*index)),
        _ => (member(name), None),
    }
}

fn strip_lambda(t: &TType) -> &TType {
    match t {
        TType::Lambda { kind: crate::tasty::tree::LambdaKind::Type, result, .. } => strip_lambda(result),
        other => other,
    }
}

/// Whether the class at `addr` has `scala.AnyVal` among its parents: a value class, known when
/// the class is entered, since erasure asks it of every class a signature names, completed or
/// not.
fn extends_any_val(tasty: &TastyFile, addr: Addr) -> bool {
    Decoder::new(tasty).class_parents(addr).iter().any(|p| {
        let TType::TypeRef(prefix, n) = p else { return false };
        let mut s = String::new();
        tasty.simple(*n) == Some("AnyVal") && write_path(tasty, prefix, &mut s) && s == "scala"
    })
}

/// Whether a TASTy prefix is `scala.scalajs.js` or a package or object inside it.
pub(super) fn is_scalajs_path(tasty: &TastyFile, t: &TType) -> bool {
    let mut s = String::new();
    write_path(tasty, t, &mut s) && (s == "scala.scalajs.js" || s.starts_with("scala.scalajs.js."))
}

/// Scala.js registers the constructors that are neither protected nor private; a `private[p]` one
/// counts, a `protected[p]` one does not.
fn ctor_hidden(m: &crate::tasty::tree::Mods) -> bool {
    m.flags.has(tags::PROTECTED) || (m.flags.has(tags::PRIVATE) && m.within.is_none())
}

/// The bit of a meta annotation of `scala.annotation.meta` by its name: scalac's
/// `NonBeanMetaAnnots`, which `PostTyper` keeps an annotation on a field, an accessor, a
/// parameter or a setter by.
pub(crate) fn meta_annotation(name: &str) -> u8 {
    match name {
        "field" => META_FIELD,
        "getter" => META_GETTER,
        "setter" => META_SETTER,
        "param" => META_PARAM,
        "companionClass" => META_COMPANION_CLASS,
        "companionMethod" => META_COMPANION_METHOD,
        "beanGetter" | "beanSetter" => META_BEAN,
        _ => 0,
    }
}

pub(crate) const META_FIELD: u8 = 1;
pub(crate) const META_GETTER: u8 = 2;
pub(crate) const META_SETTER: u8 = 4;
pub(crate) const META_PARAM: u8 = 8;
pub(crate) const META_COMPANION_CLASS: u8 = 16;
pub(crate) const META_COMPANION_METHOD: u8 = 32;
pub(crate) const META_BEAN: u8 = 64;
/// scalac's `NonBeanMetaAnnots`.
pub(crate) const META_NON_BEAN: u8 = 63;
/// scalac's `MetaAnnots`, the bean getter's and setter's with them.
pub(crate) const META_ALL: u8 = 127;

fn is_reflect_annotation(tasty: &TastyFile, t: &TType) -> bool {
    let TType::TypeRef(prefix, n) = t else { return false };
    let mut s = String::new();
    tasty.simple(*n) == Some("EnableReflectiveInstantiation") && write_path(tasty, prefix, &mut s) && s == "scala.scalajs.reflect.annotation"
}

fn write_path(tasty: &TastyFile, t: &TType, out: &mut String) -> bool {
    fn path(tasty: &TastyFile, t: &TType, out: &mut String) -> bool {
        match t {
            TType::Package(n) => {
                tasty.write_name(*n, out);
                true
            }
            TType::This(inner) => path(tasty, inner, out),
            TType::TermRef(p, n) | TType::TypeRef(p, n) => {
                if !path(tasty, p, out) {
                    return false;
                }
                out.push('.');
                tasty.write_name(tasty.source_name(*n), out);
                true
            }
            _ => false,
        }
    }
    path(tasty, t, out)
}

/// The variance a type parameter's flags declare: 1 for `+`, -1 for `-`.
fn variance_of(flags: crate::tasty::tree::Flags) -> i8 {
    if flags.has(tags::COVARIANT) {
        1
    } else if flags.has(tags::CONTRAVARIANT) {
        -1
    } else {
        0
    }
}

impl<'a> Worker<'a> {
    /// The message and the version of the `@deprecated` of the loaded member `sym` or class
    /// `class`, read of its pickle (`typer::deprecation`): its first and second arguments where
    /// they are strings.
    pub(crate) fn loaded_deprecation(&mut self, sym: Option<SymId>, class: Option<ClassId>, alias: Option<AliasId>) -> (Option<String>, Option<String>) {
        let Some(loaded) = self.loaded.as_ref() else { return (None, None) };
        let at = match (sym, class, alias) {
            (Some(s), _, _) => loaded.syms.get(&s).map(|l| (l.file, l.addr)),
            (_, Some(c), _) => loaded.classes.get(&c).map(|l| (l.file, l.addr)),
            (_, _, Some(a)) => loaded.aliases.get(&a).map(|l| (l.file, l.addr)),
            _ => None,
        };
        let Some((file, addr)) = at else { return (None, None) };
        let tasty = self.tasty(file);
        let annots = Decoder::new(&tasty).annotations_at(addr);
        for a in annots {
            let TType::TypeRef(_, n) = &a.class else { continue };
            if tasty.simple(*n) != Some("deprecated") {
                continue;
            }
            // The strings read off the file alone: its names' cache is the loader's lock holder's
            // (`lname`), and a forked worker checks a deprecated reference outside the lock.
            let string = |arg: Option<&AnnotArg>| match arg {
                Some(AnnotArg::Str(s)) => Some(tasty.name(tasty.source_name(*s))),
                _ => None,
            };
            return (string(a.args.first()), string(a.args.get(1)));
        }
        (None, None)
    }

    /// Whether the loaded member `sym` carries `@scala.annotation.publicInBinary` (dotty's `hasPublicInBinary`), read
    /// off its pickle: the annotation's class by its package and its name.
    pub(crate) fn loaded_public_in_binary(&mut self, sym: SymId) -> bool {
        let Some((file, addr)) = self.loaded.as_ref().and_then(|l| l.syms.get(&sym)).map(|l| (l.file, l.addr)) else { return false };
        let tasty = self.tasty(file);
        let annots = Decoder::new(&tasty).annotations_at(addr);
        annots.iter().any(|a| match &a.class {
            TType::TypeRef(prefix, n) => tasty.simple(*n) == Some("publicInBinary") && matches!(&**prefix, TType::Package(p) if tasty.name(*p) == "scala.annotation"),
            _ => false,
        })
    }
}

/// A context bound's evidence name, `evidence$<n>` of dotty's `ContextBoundParamName` (a unique name of the
/// separator `evidence$`), not a parameter written so.
fn is_context_bound_name(tasty: &TastyFile, n: u32) -> bool {
    matches!(tasty.names.get(n as usize), Some(crate::tasty::TName::Unique { separator, .. }) if tasty.simple(*separator) == Some("evidence$"))
}
