use crate::arena::Arena;
use crate::ast::{mods, DefId, Mods};
use crate::intern::{FxMap, Interner, Name};
use crate::arena::{CellRef, Cells};
use crate::source::{FileId, Span};
use crate::types::*;
use crate::tir::NO_TYPE;
use std::sync::Arc;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Owner {
    Package(PkgId),
    Class(ClassId),
    /// A local definition inside a block.
    Local,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum ClassKind {
    Class,
    Trait,
    Object,
    Enum,
    EnumCase,
    Opaque,
    Builtin,
    /// The anonymous class backing a structural `given ... with`.
    GivenImpl,
    /// The class of a `new T { ... }` expression, owned by the scope where it stands.
    Anon,
}

/// A function interface entered in the root scala package (Definitions.scala 1626–1643,
/// 1652–1672 and NameOps.scala 195–253).
#[derive(Clone, Copy, PartialEq, Eq)]
pub(crate) enum FunctionInterface {
    Plain(u32),
    Context(u32),
    Impure(u32),
    ImpureContext(u32),
    Xxl,
}

impl FunctionInterface {
    pub fn declared(name: &str) -> Option<Self> {
        if name == "FunctionXXL" {
            return Some(Self::Xxl);
        }
        let (impure, name) = name.strip_prefix("Impure").map_or((false, name), |s| (true, s));
        let (context, name) = name.strip_prefix("Context").map_or((false, name), |s| (true, s));
        let digits = name.strip_prefix("Function")?;
        if !digits.bytes().all(|b| b.is_ascii_digit()) {
            return None;
        }
        let n = digits.parse::<i32>().ok()? as u32;
        Some(match (impure, context) {
            (false, false) => Self::Plain(n),
            (false, true) => Self::Context(n),
            (true, false) => Self::Impure(n),
            (true, true) => Self::ImpureContext(n),
        })
    }

    pub fn arity(self) -> Option<usize> {
        match self {
            Self::Xxl => None,
            Self::Plain(n) | Self::Context(n) | Self::Impure(n) | Self::ImpureContext(n) => Some(n as usize),
        }
    }

    pub fn context_arity(self) -> Option<usize> {
        match self {
            Self::Context(n) | Self::ImpureContext(n) => Some(n as usize),
            _ => None,
        }
    }
}

/// How a class relates to JavaScript (Scala.js facade syntax).
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum JsKind {
    /// An ordinary Scala class.
    Scala,
    /// `@js.native`: a type that JavaScript defines. Nothing is emitted for it; its members are
    /// plain properties and methods of the receiver.
    Native,
    /// A class or trait with a native ancestor (`extends js.Object`): its instances are plain JS
    /// objects whose properties carry the verbatim member names.
    Object,
}

/// Where a native class, object, def or val lives in JavaScript.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum JsBinding {
    /// `@JSImport("module", "name")`, an index into `Program::js_imports`.
    Import(u32),
    /// `@JSGlobal("name")`: a global identifier.
    Global(Name),
    /// `@JSGlobalScope`: an object whose members are global identifiers.
    GlobalScope,
}

/// The generation of all the classes' nested classes and type aliases at once, advanced where every
/// one may have changed (a retype): what a class's bases were searched for by name is of one such
/// generation (`members::InheritedNamed`).
pub static TYPE_MEMBERS_GENERATION: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);

/// The order of the writes to the classes' nested classes and type aliases (`type_member_written`).
static TYPE_MEMBER_WRITES: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);

/// The place in that order of the last write of a name of each bucket (a name's number modulo the
/// buckets): what was read of the tables before it is to be read again for that name alone, as dotty's
/// `invalidateMemberCaches` drops the cached members of the name entered (`myMemberCache.remove`).
static TYPE_MEMBER_NAME_WRITES: [std::sync::atomic::AtomicU64; 256] = [const { std::sync::atomic::AtomicU64::new(0) }; 256];

/// Every class's nested classes and type aliases may have changed (`TYPE_MEMBERS_GENERATION`).
#[inline]
pub fn type_members_changed() {
    TYPE_MEMBERS_GENERATION.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
}

/// A nested class or a type alias named `name` was entered or replaced, its table holding it already.
#[inline]
pub fn type_member_written(name: Name) {
    let at = TYPE_MEMBER_WRITES.fetch_add(1, std::sync::atomic::Ordering::AcqRel) + 1;
    TYPE_MEMBER_NAME_WRITES[name.0 as usize % 256].fetch_max(at, std::sync::atomic::Ordering::AcqRel);
}

/// The place in the order of writes now, taken before the tables are read.
#[inline]
pub fn type_member_stamp() -> u64 {
    TYPE_MEMBER_WRITES.load(std::sync::atomic::Ordering::Acquire)
}

/// Whether a nested class or a type alias of `name`'s bucket was written after `stamp`.
#[inline]
pub fn type_member_written_since(name: Name, stamp: u64) -> bool {
    TYPE_MEMBER_NAME_WRITES[name.0 as usize % 256].load(std::sync::atomic::Ordering::Acquire) > stamp
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Completion {
    NotStarted,
    InProgress,
    Done,
    /// A signature whose inference met a macro of the run at typing time: each reader suspends its
    /// own unit and reads an error value, as dotty's `SuspendCompleter` (`Worker::uncompleted_sig`).
    Suspended,
}

impl Completion {
    /// Whether the completion is over, its signature published or suspended.
    #[inline]
    pub fn is_complete(self) -> bool {
        matches!(self, Completion::Done | Completion::Suspended)
    }
}

#[derive(Clone, Debug)]
pub struct ParamSig {
    pub name: Name,
    pub ty: TypeId,
    pub by_name: bool,
    pub repeated: bool,
    pub has_default: bool,
    pub sym: SymId,
}

#[derive(Clone, Debug, Default)]
pub struct ClauseSig {
    pub params: Vec<ParamSig>,
    pub is_using: bool,
    pub is_implicit: bool,
}

#[derive(Clone, Debug)]
pub struct MethodSig {
    pub tparams: Vec<TParamId>,
    pub clauses: Vec<ClauseSig>,
    pub ret: TypeId,
    /// The erasure provenance (dotty's `TypeErasure` reads the declaration): the type as the source
    /// declares it, a parameter's (its symbol's signature) or the result's, where the type holds less
    /// of it than the erasure and the pickle read (`V | V`, which the store makes `V`; an alias of a
    /// `*:` chain, which a use makes its tuple class); `NO_TYPE` elsewhere (`Worker::declared_view`).
    /// It sits in the record's padding.
    pub declared: TypeId,
}

impl MethodSig {
    pub fn value(ty: TypeId) -> MethodSig {
        MethodSig { tparams: Vec::new(), clauses: Vec::new(), ret: ty, declared: NO_TYPE }
    }

    /// The clauses of a right-associative extension method, the first `ext_clauses` of them the
    /// extension's, in the order dotty's `Desugar.extMethod` declares them (`rightAssocParams`),
    /// by their index here: the extension's using clauses before its receiver, the method's first
    /// clause, the receiver's and the extension's using clauses after it, the method's others.
    /// None where the method's first clause is no single parameter or a using clause: its
    /// clauses keep their order.
    pub fn right_assoc_order(&self, ext_clauses: usize) -> Option<Vec<usize>> {
        let own = self.clauses.get(ext_clauses)?;
        if own.is_using || own.params.len() != 1 {
            return None;
        }
        let receiver = (0..ext_clauses).find(|&i| !self.clauses[i].is_using)?;
        let mut order: Vec<usize> = (0..self.clauses.len()).collect();
        let first = order.remove(ext_clauses);
        order.insert(receiver, first);
        Some(order)
    }
}

/// What a recursive reference reads for a definition whose result type is being inferred, once
/// the error is reported.
pub static ERROR_SIG: MethodSig = MethodSig { tparams: Vec::new(), clauses: Vec::new(), ret: ERROR, declared: crate::tir::NO_TYPE };

#[derive(Clone)]
pub struct ClassInfo {
    pub name: Name,
    pub kind: ClassKind,
    pub mods: Mods,
    pub owner: Owner,
    pub file: FileId,
    pub def: Option<DefId>,
    pub span: Span,
    /// For an anonymous class made while an inline method expanded: the file of the outermost
    /// call site, whose module holds the class, since the site's typing makes it and names it.
    pub made_at: Option<FileId>,
    /// For a named class a quote defines, one class across the quote's expansions where each
    /// anonymous one is copied (`Copier::expr`): the file of the first expansion's outermost
    /// site, whose module holds the class in a module's JVM products, as dotty's splice puts the
    /// quote's tree into the site's unit (`Worker::place_quoted_classes`). The class stays its
    /// template's file's otherwise: typing the site again does not make it anew.
    pub placed_at: Option<FileId>,
    pub tparams: Vec<TParamId>,
    pub parents: Vec<TypeId>,
    /// How many of `parents`, at the end, dotty's `Desugar.classDef` gives the class rather than
    /// its source: `Product` and `Serializable` of a case class or object, an enum's `Enum`.
    pub desugared_parents: u8,
    /// How many of `base_types` after the class itself are classes `Desugar.classDef` gives a
    /// case class or an enum (`Serializable`, `Product`, `Equals`, `Enum`), as the linearisation
    /// places them first: walks to which they bring nothing (givens, target names, trait
    /// initialisers, outer instances) start after them, so that they cost no case class a visit.
    pub rule_prefix: u8,
    /// How many of `base_types` after the class itself the mirror parent brings that
    /// `SyntheticMembers.addMirrorSupport` adds after typing (`addParent`'s `installAfter` of
    /// `PostTyper`), first in the linearisation and counted in `rule_prefix`: the backends, the
    /// products and the override checks read them; the typer's member lookup and subtyping do
    /// not, as dotty's typer does not see them (`Worker::typer_bases_from`).
    pub post_typer_bases: u8,
    /// Whether a parent the source writes did not resolve (an error was reported there): what
    /// the class inherits is unknown, so it is not held to implement it.
    pub parent_failed: bool,
    /// A local or anonymous class made by a typing of an assignment operator's operands that was dropped
    /// for another (`Worker::drop_made`): it and what is nested in it are no classes of the program.
    pub dropped: bool,
    /// The class this one extends, directly or through a trait that extends a class.
    pub superclass: Option<ClassId>,
    /// The classes that have this one as their superclass.
    pub subclasses: Vec<ClassId>,
    pub members: FxMap<Name, SymId>,
    pub member_order: Vec<SymId>,
    /// The names of `members` and `extensions`, a bit each (`name_bit`), set wherever either
    /// gains one: dotty's `memberNames` of the class's own scope, so that a lookup of a name
    /// whose bit is clear needs no probe of the table (`ClassInfo::may_have`).
    pub names_mask: u64,
    pub nested: FxMap<Name, ClassId>,
    pub type_aliases: FxMap<Name, AliasId>,
    /// The values of `nested` and `type_aliases`, each once, in the order the class declares
    /// them: the order they were entered in, a source's as its body is walked, a library
    /// class's as its pickle or its class file lists them. A name entered again keeps its place
    /// (`order_nested`, `order_alias`).
    pub type_order: Vec<TypeDecl>,
    pub companion: Option<ClassId>,
    pub module_sym: Option<SymId>,
    pub children: Vec<ClassId>,
    pub ctor: Vec<ClauseSig>,
    /// Constructor parameter symbols per clause, created by the namer.
    pub ctor_syms: Vec<Vec<SymId>>,
    /// A case class's selectors `_1` .. `_N` by the index of the parameter of the first clause
    /// each reads, as the namer entered them (`mods::SELECTOR`); none where it entered none.
    pub selectors: Vec<Option<SymId>>,
    /// All ancestors (self first), each as a type in terms of this class's type parameters.
    pub base_types: Vec<(ClassId, TypeId)>,
    pub ordinal: u32,
    pub underlying: Option<TypeId>,
    /// Of an opaque type: whether its right side names a JavaScript type the std holds as an
    /// alias of a Scala type (`opaque type O = js.Array[Int]`), which `underlying` no longer
    /// tells, as `AliasInfo::js` of an alias.
    pub underlying_js: bool,
    /// `@objectFunction`, of the std's traits that make a collection a function (scala-library's
    /// `collection.Map`, `Seq` and `Set`): the instances of a class that is a function through one of
    /// them stay objects (`emit::is_callable_class`).
    pub object_function: bool,
    pub(crate) function_interface: Option<FunctionInterface>,
    pub extensions: Vec<SymId>,
    pub givens: Vec<SymId>,
    /// For enum cases without parameters: the value symbol in the enum companion.
    pub singleton: Option<SymId>,
    /// For an object defined in a block: the local lazy val that holds its one instance per
    /// run of the block; the class itself is an ordinary lifted class.
    pub local_module: Option<SymId>,
    /// For an object nested in a class or trait, from source or from a jar: the lazy val of the
    /// outer that holds its one instance per enclosing instance, as scalac's module val `val X:
    /// X.type = new X.type()`; the class itself is an ordinary inner class taking the outer
    /// instance first.
    pub inner_object: Option<SymId>,
    /// For enums with constructor parameters or initialisers: every case runs them through
    /// `$init`, and the values are created when the companion is initialised.
    pub stateful: bool,
    /// A member of the class is exported to JavaScript (`Symbols::js_export_names`).
    pub js_exports: bool,
    /// Whether the body has `export` clauses.
    pub has_exports: bool,
    /// Whether its export clauses' forwarders are made, which a class makes once (dotty's
    /// `processExports` in its completer), whatever typing reaches its definition again.
    pub forwarders_made: bool,
    /// The name of the body's `self =>` alias, or `EMPTY`.
    pub self_alias: Name,
    pub has_imports: bool,
    /// Whether the body has expression statements, or for a trait vals with an initialiser.
    pub has_statements: bool,
    /// A class read from a pickle whose template runs no initialiser, as `TreeUnpickler.indexStats`
    /// finds its `NoInits`: no statement, and each of its terms a method, deferred or lazy (a
    /// module's val is); a class of a source reads its definition instead.
    pub read_no_inits: bool,
    /// A class read from a pickle whose primary constructor the pickle marks `STABLE`: the flag
    /// `SymDenotations.setStableConstructor` gave it where it was compiled, which `TreePickler` writes for a
    /// stable method and `TreeUnpickler` reads back: what the reference asks of a creation of the class
    /// (`TreeInfo.isPureApply`).
    pub read_ctor_stable: bool,
    /// `NoInits` as the typer decided it at the class's completion (`Worker::class_no_inits`:
    /// `TreeInfo.parentsKind` and `defKind` over its source, `TreeUnpickler.indexStats` over its
    /// pickle), for the emitters: 0 undecided, 1 none, 2 initialises.
    pub no_inits_recorded: u8,
    /// Whether the class's completion recorded a demand or a report (`Worker::complete_class`),
    /// as a signature's does (`SymInfo::completion_noted`).
    pub completion_noted: bool,
    /// A `@javaDefined` stand-in of the standard library that a definition of the same name in
    /// package `scala` took the place of; it is left out of the program.
    pub replaced: bool,
    /// An object `Desugar.classDef` made, the companion of a case class or of a class with a
    /// `derives` clause that has none written (`Ast::synthetic_companions`): the targets write it
    /// as scalac's synthetic module (final, a case class's with its `toString`).
    pub synthetic_companion: bool,
    pub js: JsKind,
    pub js_binding: Option<JsBinding>,
    /// Whether the class or one of its ancestors overloads a name.
    pub has_overloads: bool,
    /// Whether the output names of the members were settled, for a class compiled from a jar.
    pub named_for_output: bool,
    /// `extends AnyVal`: an ordinary class in the output, structurally equal and hashed.
    pub value_class: bool,
    /// The secondary constructors (`def this(...)`), in order, and the symbol that stands for
    /// the primary one next to them, made once the class has any.
    pub ctors: Vec<SymId>,
    pub primary_ctor: Option<SymId>,
    /// The `T` of a `self: T =>` declaration, in terms of the class's type parameters, and
    /// what `this` is inside the body then: the class's own type with `T`.
    pub declared_self: Option<TypeId>,
    pub this_type: Option<TypeId>,
    /// Whether an ancestor declares a type member, which a lookup in the body then walks to.
    pub inherits_types: bool,
    /// Whether an ancestor has export clauses (`has_exports`), whose type forwarders a lookup of
    /// a class's companion as a term reads (`Worker::class_exported_alias_term`).
    pub inherits_exports: bool,
    /// Whether no ancestor declares an extension method, as the completion found; false until
    /// then, where an instance's extensions are looked for along its ancestors.
    pub no_inherited_extensions: bool,
    /// Whether a base of this class is met from several parents' instances, its own or an ancestor's: its
    /// base types for them are `base_type_of`'s, not the linearisation's record.
    pub meets_in_bases: bool,
    /// Whether the type parameters were made, with their first-order bounds, before the class's
    /// completion, which a type application of the class asked for (dotty's `TypeParamsCompleter`):
    /// the completion takes them as they are.
    pub tparams_made: bool,
    /// The companion `Desugar.classDef` makes for a case class the source writes none for
    /// (`companionDefs`): the namer's, without a definition, or a pickle's synthesized one.
    pub made_companion: bool,
    /// The forwarders of the class's export clauses whose qualifier is a value, each with the
    /// path it calls its member through (`typer::value_exports`), kept off the symbols: few
    /// classes have any.
    pub forwarders: Vec<(SymId, Arc<Forward>)>,
    /// The class declares its methods' default getters as members and holds no record of the defaults
    /// (`Symbols::declares_getter_members`).
    pub getter_members: bool,
}

impl ClassInfo {
    /// The file whose module the class belongs to.
    pub fn module_file(&self) -> FileId {
        self.made_at.or(self.placed_at).unwrap_or(self.file)
    }

    /// The name a case class or a case object prints itself by (its `productPrefix`): its own,
    /// where the copy of one an inline body defines goes by its name and its expansion's site
    /// (`C$<site>`, `Worker::local_class_name`).
    pub fn product_name<'a>(&self, name: &'a str) -> &'a str {
        if self.made_at.is_some() && self.owner == Owner::Local && self.kind != ClassKind::Anon && self.mods & crate::ast::mods::CASE != 0 {
            return name.split('$').next().unwrap_or(name);
        }
        name
    }

    /// The name of the class `name` names as the program's own: an upstream pickle's inner
    /// companion object, whose class has scalac's module class name (`E$`), by the object's
    /// name, as the program's own class of it has it.
    pub fn source_name<'a>(&self, name: &'a str) -> &'a str {
        match name.strip_suffix('$') {
            Some(stem) if self.inner_object.is_some() && self.companion.is_some() => stem,
            _ => name,
        }
    }
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum SymKind {
    Val,
    Var,
    Def,
    Param,
    Object(ClassId),
    EnumValue(ClassId),
    Given,
    /// The entry of a name with several definitions in one scope: the alternatives are in
    /// `Symbols::overloads`. No definition and no expression refers to it; lookups resolve it.
    Overloaded(u32),
}

/// A symbol's record stays 136 bytes: every symbol of a build is one, in every resident too.
#[cfg(target_pointer_width = "64")]
const _: () = assert!(std::mem::size_of::<SymInfo>() == 136);

#[derive(Clone)]
pub struct SymInfo {
    pub name: Name,
    pub kind: SymKind,
    pub mods: Mods,
    pub owner: Owner,
    pub file: FileId,
    pub def: Option<DefId>,
    pub span: Span,
    pub sig: Option<Arc<MethodSig>>,
    pub is_extension: bool,
    pub ext_tparams: u8,
    pub ext_clauses: u8,
    /// JS expansion template from `@js("...")`.
    pub intrinsic: Option<Arc<str>>,
    /// Index into `Program::js_imports` for `@jsImport` and `@JSImport` definitions.
    pub js_import: Option<u32>,
    /// `@JSGlobal("name")` on a def or val: the global identifier it stands for.
    pub js_global: Option<Name>,
    /// `@JSName("name")`: the JavaScript property name of a member of a JS type.
    pub js_name: Option<Name>,
    /// `@JSBracketAccess`: `apply` reads `recv[key]` and `update` writes it.
    pub js_bracket: bool,
    /// `@JSName(js.Symbol.iterator)` from a jar: `js_name` is the well-known symbol's name, and
    /// the property is `recv[Symbol.iterator]`.
    pub js_symbol: bool,
    /// Set for a val that implements a parameterless def of a parent trait.
    pub needs_accessor: bool,
    /// Set for a var that implements an abstract setter (an abstract var's, or a declared
    /// `def x_=`): its JavaScript class writes the setter method beside the getter; and for a val
    /// of a jar's class read through a getter (`check_member`), whose setter takes the value a
    /// subclass's overriding val assigns.
    pub needs_setter: bool,
    /// `private[scope]`: unlike a plain private member it is inherited and can be overridden.
    pub scoped_private: bool,
    /// Set for a val with an initialiser that a constructor parameter of a subclass overrides:
    /// the parameter is set first and keeps the field.
    pub overridden_by_param: bool,
    /// Whether a parameterless def is a stable path (dotty's `StableRealizable` on a def): an
    /// export's forwarder of a stable member, whose result is that member's singleton, or a
    /// library's def its pickle marks `STABLE`.
    pub stable: bool,
    /// The type alias a case class's field is declared as (`n: Count` with `type Count = Long`),
    /// through `declared_alias`: dotty's `info.typeSymbol` is the alias, no primitive class, so
    /// `SyntheticMembers.equalsBody` compares it with the references (`tir::equals_order`), while
    /// `chooseHashcode`'s `classSymbol` sees through it; the products pickle the field's type as
    /// it is written. The alias's id plus one, 0 for none, which the record's padding holds.
    pub declared_alias_id: u32,
    pub is_main: bool,
    /// For givens backed by a class (`given ... with`).
    pub impl_class: Option<ClassId>,
    pub by_name: bool,
    /// `@javaDefined`: callable with or without an empty argument list, as scalac allows for
    /// methods defined in Java.
    pub java_defined: bool,
    /// `@jvmEvidence`: the definition's `ClassTag` context bounds are evidence the JVM alone
    /// evaluates. Where it is erased the signature has no parameter for it, and the bits name
    /// the type parameters whose tag a call still has to find (`Worker::erased_evidence`).
    pub jvm_evidence: bool,
    /// `@jvmEvidence` on a definition of the std itself, by the file it stands in: a standard tag
    /// such a member is passed is bound by no text of the member in the JavaScript output
    /// (`Program::std_evidence_of`).
    pub std_evidence: bool,
    pub erased_tags: u32,
    /// Set for the entry of a class member whose name an ancestor has a method for. Whether it
    /// overrides what it meets there or is overloaded with it is settled by the first lookup,
    /// until which `merge_pending` stays set.
    pub meets_inherited: bool,
    pub merge_pending: bool,
    /// Set for an overload set that a merge with the inherited alternatives replaced in its
    /// class (`Worker::merge_inherited`): it keeps its alternatives for a reader that took it
    /// before (a published record is not changed under its readers), and
    /// the passes over the sets pass it by.
    pub superseded: bool,
    /// Set for a method that an overloaded name stands for, in its own class or in a subclass.
    /// A block's value while its own initialiser is typed: a read of it then stands at its own
    /// statement, which the forward-reference check tells at the read's place (`typer::forward`).
    /// Set and cleared by the worker that types the block's statement, within that statement: a
    /// block's symbols are that worker's alone until its body is published, the statement done.
    pub initialising: bool,
    pub alternative: bool,
    /// Annotated `@scala.annotation.unchecked.uncheckedOverride`, the annotation resolved where the definition stands
    /// (`Worker::mark_unchecked_override`) or read from a library member's TASTy: marked as an override
    /// (`RefChecks.isMarkedOverride`).
    pub unchecked_override: bool,
    /// dotty's `Synthetic`: a pattern definition's holder (`Ast::patdef_holders`,
    /// `Desugar.makePatDef`'s `patMods`), or a definition a pickle marks `SYNTHETIC`; a copy
    /// keeps it, reflection reports it and the pickle writes it.
    pub synthetic: bool,
    /// A method whose name is of the DefaultGetter kind (dotty's `DefaultGetterName(m, i)`, `m$default$N`): the getter
    /// member of the default of method `m`'s parameter `i`, as a loaded class's pickle or a converted class's records
    /// it. Set by the kind alone, never by a spelling (`Symbols::getter_mark`).
    pub default_getter: bool,
    /// Whether the method has a name of its own in the output, and that name: an alternative of an
    /// overloaded name.
    pub dispatch: Dispatch,
    flags: u8,
}

/// What a value export's forwarder reaches: its qualifier, the path the clause's qualifier is
/// typed as (an index of the typer's value imports, `ValueImport`, or `Forward::STATIC`), and the
/// member it calls.
#[derive(Clone, Debug)]
pub struct Forward {
    pub path: u32,
    pub target: SymId,
    /// The span of the export selector's clause (`Import::span`) and the forwarder's place among
    /// the member's alternatives, which give its position in the clause as a build computes it
    /// (`value_exports::selector_span`): a body edit moves it with the clause.
    pub clause: crate::source::Span,
    pub alt: u32,
    /// The companion extension method of an export clause inside an extension group (dotty's
    /// `pathMethod`): the forwarder is an extension method whose leading parameters are the
    /// method's, its receiver the method's call on them (`Namer.exportForwarders`); `path` is
    /// `STATIC`.
    pub path_method: Option<SymId>,
}

impl Forward {
    /// The path of a package's member (`export lib.internal.{Version, show}`): no value, the
    /// member named statically, as dotty's forwarder selects it on the package's `TermRef`.
    pub const STATIC: u32 = u32::MAX;

    pub fn is_static(&self) -> bool {
        self.path == Self::STATIC
    }
}

impl SymInfo {
    const COMPLETION_NOTED: u8 = 1;
    const GETTER_UNCHECKED_VARIANCE: u8 = 2;
    const IMPORTED_SUPER_ACCESSOR: u8 = 4;

    /// A bodyless super accessor declaration read from a trait's pickle.
    pub fn imported_super_accessor(&self) -> bool {
        self.flags & Self::IMPORTED_SUPER_ACCESSOR != 0
    }

    pub fn mark_imported_super_accessor(&mut self) {
        self.flags |= Self::IMPORTED_SUPER_ACCESSOR;
    }

    /// Whether the completion of the signature recorded a demand of another completion or a
    /// report of its own (`DiagOwner::sig`): a later reader depends on what it demanded, as a
    /// reader of a completed denotation does on its completer's work (`Worker::demand_sig_read`).
    pub fn completion_noted(&self) -> bool {
        self.flags & Self::COMPLETION_NOTED != 0
    }

    /// The completed default getter returned its parameter type under `@uncheckedVariance`.
    pub fn getter_unchecked_variance(&self) -> bool {
        self.flags & Self::GETTER_UNCHECKED_VARIANCE != 0
    }

    pub fn set_completed_sig(&mut self, sig: Arc<MethodSig>, noted: bool, getter_unchecked_variance: bool) {
        self.sig = Some(sig);
        self.flags &= !Self::GETTER_UNCHECKED_VARIANCE;
        if noted {
            self.flags |= Self::COMPLETION_NOTED;
        }
        if getter_unchecked_variance {
            self.flags |= Self::GETTER_UNCHECKED_VARIANCE;
        }
    }

    /// The type alias a case class's field is declared as (`SymInfo::declared_alias_id`).
    pub fn declared_alias(&self) -> Option<AliasId> {
        self.declared_alias_id.checked_sub(1).map(AliasId)
    }

    pub fn set_declared_alias(&mut self, a: Option<AliasId>) {
        self.declared_alias_id = a.map_or(0, |a| a.0 + 1);
    }
}

/// Whether a method's name in the output is settled, and what it is where it is not its own: the
/// name is part of the state, so that every holder of the record, a copy of it among them, has it.
/// One word, so that the record is no wider for it: three values for the states without a name,
/// every other a name, which `named` puts above them.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Dispatch(u32);

impl Dispatch {
    pub const UNKNOWN: Dispatch = Dispatch(0);
    pub const IN_PROGRESS: Dispatch = Dispatch(1);
    pub const PLAIN: Dispatch = Dispatch(2);
    /// The first word that is a name's.
    const NAMES: u32 = 3;

    /// The method goes by `n` in the output. A name is an index into the interner's strings, far
    /// below the words left; the sum is checked all the same, so that no name is ever read as a
    /// state without one.
    #[inline]
    pub fn named(n: Name) -> Dispatch {
        Dispatch(n.0.checked_add(Self::NAMES).expect("a name below the state's own words"))
    }

    /// The name the method goes by in the output, where it is not its own.
    #[inline]
    pub fn name(self) -> Option<Name> {
        self.0.checked_sub(Self::NAMES).map(Name)
    }

    /// Whether the method goes by a name of its own in the output.
    #[inline]
    pub fn is_named(self) -> bool {
        self.0 >= Self::NAMES
    }
}

#[derive(Clone)]
pub struct TParamInfo {
    pub name: Name,
    pub variance: i8,
    /// How many type arguments the parameter takes; 0 for a type.
    pub arity: u8,
    pub upper: TypeId,
    pub lower: TypeId,
    /// The variances a higher-kinded parameter declares for its own parameters (`CC[X, +Y]`);
    /// empty where they are all invariant.
    pub hk_variances: Box<[i8]>,
    /// The upper bound as declared, where the erasure reads more of it than `upper` holds
    /// (`MethodSig::declared`); `NO_TYPE` elsewhere.
    pub declared_upper: TypeId,
    /// Whether the upper bound is written as an alias's application (`L[S]`), which teq keeps as its expansion: an
    /// F-bound there is no class's application to narrow (`TypeOps.boundsViolations`' `massage`).
    pub upper_through_alias: bool,
}

#[derive(Clone)]
pub struct AliasInfo {
    pub name: Name,
    /// An abstract member's upper bound written as an alias's application (`TParamInfo::upper_through_alias`).
    pub upper_through_alias: bool,
    /// Annotated `@scala.annotation.unchecked.uncheckedOverride`, the annotation typed where the member stands as it
    /// completes (`Worker::annotated_unchecked_override`): marked as an override (`RefChecks.isMarkedOverride`).
    pub unchecked_override: bool,
    pub owner: Owner,
    pub file: FileId,
    /// Absent for an alias read from a library, which completes through `Typer::loaded`.
    pub def: Option<DefId>,
    pub tparams: Vec<TParamId>,
    pub rhs: TypeId,
    /// The bounds of an abstract type member (`type T >: L <: U`), which has no `rhs`; over
    /// the parameters as lambdas for a member that takes arguments.
    pub bounds: Option<(TypeId, TypeId)>,
    /// Annotated `@deprecated` (`typer::deprecation`).
    pub deprecated: bool,
    /// Whether its right side names a JavaScript type the std holds as an alias of a Scala type
    /// (`type Values = js.Array[Int]`), through any aliases of one: set as the alias completes,
    /// since `rhs` holds the Scala type (`Worker::alias_names_js`).
    pub js: bool,
    /// The right-hand side as declared, where the erasure reads more of it than `rhs` holds
    /// (`MethodSig::declared`): a `*:` chain spelled to the `EmptyTuple` alias, a union of one
    /// type twice, a reference to such an alias; of an abstract member, its upper bound so;
    /// `NO_TYPE` elsewhere.
    pub declared_rhs: TypeId,
    /// An export's type forwarder (dotty's `Exported`): `FINAL EXPORTED` in the pickle, and, where
    /// it names a class whose companion no term of the name forwards, that class's companion as
    /// a term of its owner (`NamerOps.typeConstructorCompanion`).
    pub exported: bool,
    /// Whether the completion recorded a demand of another completion or a report of its own
    /// (`Worker::complete_alias_now`): a later reader depends on what it demanded, as for a
    /// signature (`SymInfo::completion_noted`). Written before the alias is published.
    pub completion_noted: bool,
}

impl AliasInfo {
    #[inline]
    pub fn is_abstract(&self) -> bool {
        self.bounds.is_some()
    }
}

#[derive(Default, Clone)]
pub struct PkgEntry {
    pub term: Option<SymId>,
    pub class: Option<ClassId>,
    pub alias: Option<AliasId>,
    pub pkg: Option<PkgId>,
    pub extensions: Vec<SymId>,
}

impl PkgEntry {
    /// Whether the entry holds a term, a class, an alias or a package.
    pub fn any(&self) -> bool {
        self.term.is_some() || self.class.is_some() || self.alias.is_some() || self.pkg.is_some()
    }
}

#[derive(Clone)]
pub struct PkgInfo {
    pub name: Name,
    pub parent: Option<PkgId>,
    pub entries: FxMap<Name, PkgEntry>,
    pub givens: Vec<SymId>,
    /// Files of this package that have top-level `export` clauses.
    pub export_files: Vec<FileId>,
    /// Whether every one of those files has made its forwarders (`value_exports`).
    pub forwarders_done: bool,
    /// The forwarders of the program's top-level export clauses through a value, top-level
    /// definitions of their files (the members of each file's `<source>$package`), with what each
    /// reaches (`ClassInfo::forwarders`).
    pub forwarders: Vec<(SymId, Arc<Forward>)>,
    /// The `object package` of a `package object p extends ...`: what the package's own
    /// entries lack is looked up among its members, the inherited ones included.
    pub package_object: Option<ClassId>,
    /// The package objects the class path holds for the package (`p/package` and every
    /// `p/<file>$package`), each with the file it was read from: the alternatives among which a
    /// name of the package is selected (`Worker::select_pkg_member`).
    pub package_objects: Vec<PackageObject>,
    /// The names whose selection among the package objects is reported (dotty's `dropStale`): a
    /// warning or an error, given where the name is looked up.
    pub conflicts: Vec<PkgConflict>,
    /// The warning of `dropStale` given for one name of the package, the package's only one
    /// (dotty's `ambiguityWarningIssued`), presented at the run's end: the first lookup's in one
    /// worker's walk, by the rank of the item that looked the name up (`Worker::diag_rank`).
    pub conflict_warning: Option<((u32, u32), Arc<str>)>,
}

/// A package object read from the class path: its object, and the file it was read from as a
/// package's member selection compares it (`Classpath::associated_file`).
#[derive(Clone, Debug)]
pub struct PackageObject {
    pub class: ClassId,
    pub file: Arc<crate::classpath::AssociatedFile>,
    /// Where dotty lists it among the package's objects (`packageObjs`, the package's
    /// declarations, whose order names the chosen of tied files): an object `package` before the
    /// `<file>$package` ones, each kind in class path order, as scalac 3.8.4 names them.
    pub rank: (bool, u16, u32),
}

/// A name of a package whose selection among the package objects reports: `types` for the
/// name of a type, `error` for dotty's `TypeError` where the youngest files tie (else a warning).
#[derive(Clone, Debug)]
pub struct PkgConflict {
    pub name: Name,
    pub types: bool,
    pub error: bool,
    pub msg: Arc<str>,
}

impl PkgInfo {
    /// Whether top-level export clauses add names to the package, the program's or another
    /// module's.
    pub fn has_exports(&self) -> bool {
        !self.export_files.is_empty()
    }
}

pub const ROOT_PKG: PkgId = PkgId(0);

pub struct Symbols {
    pub classes: Arena<ClassInfo>,
    pub syms: Arena<SymInfo>,
    pub tparams: Arena<TParamInfo>,
    pub aliases: Arena<AliasInfo>,
    pub pkgs: Arena<PkgInfo>,
    /// Each `SymKind::Overloaded` entry with its alternatives, in the order they were met.
    pub overloads: Arena<(SymId, Vec<SymId>)>,
    /// `@JSExport` on a member of a Scala class: the name JavaScript calls it by on an instance,
    /// where an exporter (`PrepJSExports.genExportDefs`) dispatches among the alternatives of one
    /// name. Few members have one, and the symbols' records are read by every lookup.
    pub js_export_names: crate::arena::Layered<SymId, Name>,
    /// A context bound's evidence parameter (or a class's field of it), whose name the desugaring
    /// made (dotty's `ContextBoundParamName`, pickled as a unique name of the separator
    /// `evidence$`): explicit arguments for its clause migrate (`Migrations.contextBoundParams`). A
    /// parameter written with the same name is not one. Few symbols are one, and the symbols'
    /// records are read by every lookup.
    pub context_bounds: crate::arena::Layered<SymId, ()>,
    /// The annotations installed on a binder of a type lambda, a polymorphic function type or literal (dotty's
    /// `Namer.addAnnotations`' `sym.addAnnotation`), with their file: few binders have one.
    pub binder_annots: crate::arena::Layered<TParamId, (crate::source::FileId, Vec<crate::ast::Annot>)>,
    /// Per file its place in the canonical order: a program file's id, and for the pseudo files
    /// of library bodies, which are made in the order they are demanded, the order of their
    /// keys (`Worker::rank_files`). Empty until the typer is done: what orders the output by file
    /// reads the rank, not the id.
    pub file_ranks: Vec<u32>,
    /// The definitions converted from products placed in their sources, by
    /// pseudo file and definition: each its source, an index into `product_sources`, and the byte
    /// offset of its start. Set with the ranks, from the loader's table.
    pub product_places: crate::intern::FxMap<(FileId, crate::ast::DefId), (u32, u32)>,
    /// Per source of a product's definitions, its rank among the files, the token its producer
    /// recorded and its key.
    pub product_sources: Vec<(u32, u64, String)>,
    /// The pseudo files of products, each with its owning source.
    pub product_files: crate::intern::FxMap<FileId, u32>,
    /// The methods of products whose expansions were replayed, each with its source.
    pub product_callee_sources: crate::intern::FxMap<SymId, u32>,
    /// The members of products' classes that the whole program's classes have not
    /// (`Loaded::product_synthetics`).
    pub product_synthetics: crate::intern::FxMap<SymId, ()>,
    /// The classes of products no conversion places, each with its source and offset
    /// (`Loaded::product_class_places`).
    pub product_class_places: crate::intern::FxMap<ClassId, (u32, u32)>,
    /// Per source file of top-level opaque types, the term standing for its `<file>$package`
    /// object, the prefix of their external references (dotty's `TermRef(p, F$package)`), which
    /// no package entry holds.
    pub opaque_holders: crate::intern::FxMap<FileId, SymId>,
    /// The completion cells of the classes, symbols and aliases, and the body cells of the
    /// symbols, outside the records (`Cells`).
    pub class_cells: Cells,
    pub sym_cells: Cells,
    pub body_cells: Cells,
    pub alias_cells: Cells,
    /// The class checks' cells: claimed by the worker checking a class, `Done` once its `TClass`
    /// is appended (`Worker::check_class`).
    pub check_cells: Cells,
}

/// A symbol's record with its cells: the record by `Deref`, the signature cell `state` and the
/// body cell `body` as handles.
#[derive(Clone, Copy)]
pub struct SymRef<'a> {
    pub info: &'a SymInfo,
    cells: &'a Cells,
    bodies: &'a Cells,
    id: u32,
}

impl<'a> std::ops::Deref for SymRef<'a> {
    type Target = SymInfo;
    #[inline]
    fn deref(&self) -> &SymInfo {
        self.info
    }
}

impl<'a> SymRef<'a> {
    #[inline]
    pub fn state(&self) -> CellRef<'a> {
        self.cells.cell(self.id)
    }
    #[inline]
    pub fn body(&self) -> CellRef<'a> {
        self.bodies.cell(self.id)
    }
}

pub struct SymMut<'a> {
    pub info: &'a mut SymInfo,
    cells: &'a Cells,
    id: u32,
}

impl<'a> std::ops::Deref for SymMut<'a> {
    type Target = SymInfo;
    #[inline]
    fn deref(&self) -> &SymInfo {
        self.info
    }
}

impl<'a> std::ops::DerefMut for SymMut<'a> {
    #[inline]
    fn deref_mut(&mut self) -> &mut SymInfo {
        self.info
    }
}

impl<'a> SymMut<'a> {
    #[inline]
    pub fn state(&self) -> CellRef<'a> {
        self.cells.cell(self.id)
    }
}

/// A class's record with its completion cell.
#[derive(Clone, Copy)]
pub struct ClassRef<'a> {
    pub info: &'a ClassInfo,
    cells: &'a Cells,
    id: u32,
}

impl<'a> std::ops::Deref for ClassRef<'a> {
    type Target = ClassInfo;
    #[inline]
    fn deref(&self) -> &ClassInfo {
        self.info
    }
}

impl<'a> ClassRef<'a> {
    #[inline]
    pub fn state(&self) -> CellRef<'a> {
        self.cells.cell(self.id)
    }
}

pub struct ClassMut<'a> {
    pub info: &'a mut ClassInfo,
    cells: &'a Cells,
    id: u32,
}

impl<'a> std::ops::Deref for ClassMut<'a> {
    type Target = ClassInfo;
    #[inline]
    fn deref(&self) -> &ClassInfo {
        self.info
    }
}

impl<'a> std::ops::DerefMut for ClassMut<'a> {
    #[inline]
    fn deref_mut(&mut self) -> &mut ClassInfo {
        self.info
    }
}

impl<'a> ClassMut<'a> {
    #[inline]
    pub fn state(&self) -> CellRef<'a> {
        self.cells.cell(self.id)
    }
}

/// An alias's record with its completion cell.
#[derive(Clone, Copy)]
pub struct AliasRef<'a> {
    pub info: &'a AliasInfo,
    cells: &'a Cells,
    id: u32,
}

impl<'a> std::ops::Deref for AliasRef<'a> {
    type Target = AliasInfo;
    #[inline]
    fn deref(&self) -> &AliasInfo {
        self.info
    }
}

impl<'a> AliasRef<'a> {
    #[inline]
    pub fn state(&self) -> CellRef<'a> {
        self.cells.cell(self.id)
    }
}

pub struct AliasMut<'a> {
    pub info: &'a mut AliasInfo,
    cells: &'a Cells,
    id: u32,
}

impl<'a> std::ops::Deref for AliasMut<'a> {
    type Target = AliasInfo;
    #[inline]
    fn deref(&self) -> &AliasInfo {
        self.info
    }
}

impl<'a> std::ops::DerefMut for AliasMut<'a> {
    #[inline]
    fn deref_mut(&mut self) -> &mut AliasInfo {
        self.info
    }
}

impl<'a> AliasMut<'a> {
    #[inline]
    pub fn state(&self) -> CellRef<'a> {
        self.cells.cell(self.id)
    }
}

impl Symbols {
    pub fn new() -> Symbols {
        let root = PkgInfo {
            name: crate::names::EMPTY,
            parent: None,
            entries: FxMap::default(),
            givens: Vec::new(),
            export_files: Vec::new(),
            forwarders_done: false,
            forwarders: Vec::new(),
            package_object: None,
            package_objects: Vec::new(),
            conflicts: Vec::new(),
            conflict_warning: None,
        };
        Symbols {
            classes: Arena::new(),
            syms: Arena::new(),
            tparams: Arena::new(),
            aliases: Arena::new(),
            pkgs: Arena::from_vec(vec![root]),
            overloads: Arena::new(),
            js_export_names: Default::default(),
            context_bounds: Default::default(),
            binder_annots: Default::default(),
            file_ranks: Vec::new(),
            product_places: Default::default(),
            product_sources: Vec::new(),
            product_files: Default::default(),
            product_callee_sources: Default::default(),
            product_synthetics: Default::default(),
            product_class_places: Default::default(),
            opaque_holders: Default::default(),
            class_cells: Cells::recycled(),
            sym_cells: Cells::recycled(),
            body_cells: Cells::recycled(),
            alias_cells: Cells::recycled(),
            check_cells: Cells::recycled(),
        }
    }

    /// Whether class `c` is a local class or nested in one, however deep.
    pub fn in_local_class(&self, c: ClassId) -> bool {
        let mut k = c;
        loop {
            match self.class(k).owner {
                Owner::Local => return true,
                Owner::Class(o) => k = o,
                _ => return false,
            }
        }
    }

    /// Whether class `c` is nested, however deep, in a local class a dropped typing made (`ClassInfo::dropped`).
    pub fn in_dropped_local(&self, c: ClassId) -> bool {
        let mut k = c;
        loop {
            let info = self.class(k);
            if info.dropped {
                return true;
            }
            match info.owner {
                Owner::Class(o) => k = o,
                _ => return false,
            }
        }
    }

    /// Whether class `c` is one of `files`' own: it stands in one, or an expansion at a site in
    /// one made it (`made_at`); what typing the file again makes anew.
    pub fn class_of_files(&self, c: ClassId, files: &[FileId]) -> bool {
        let info = self.class(c);
        files.contains(&info.file) || info.made_at.map_or(false, |f| files.contains(&f))
    }

    /// Another worker's tables over the same shared regions.
    pub fn attach(&self, worker: usize) -> Symbols {
        Symbols {
            classes: Arena::attach(self.classes.shared_arc(), worker),
            syms: Arena::attach(self.syms.shared_arc(), worker),
            tparams: Arena::attach(self.tparams.shared_arc(), worker),
            aliases: Arena::attach(self.aliases.shared_arc(), worker),
            pkgs: Arena::attach(self.pkgs.shared_arc(), worker),
            overloads: Arena::attach(self.overloads.shared_arc(), worker),
            js_export_names: self.js_export_names.attach(),
            context_bounds: self.context_bounds.attach(),
            binder_annots: self.binder_annots.attach(),
            file_ranks: Vec::new(),
            product_places: Default::default(),
            product_sources: Vec::new(),
            product_files: Default::default(),
            product_callee_sources: Default::default(),
            product_synthetics: Default::default(),
            product_class_places: Default::default(),
            opaque_holders: self.opaque_holders.clone(),
            class_cells: self.class_cells.attach(worker),
            sym_cells: self.sym_cells.attach(worker),
            body_cells: self.body_cells.attach(worker),
            alias_cells: self.alias_cells.attach(worker),
            check_cells: self.check_cells.attach(worker),
        }
    }

    /// The workers' own records' cells at their merged ids (`Cells::carry`): worker `k`'s new
    /// ids by own index in `classes[k]`, `syms[k]` and `aliases[k]`.
    pub fn carry_cells(&self, classes: &[Vec<u32>], syms: &[Vec<u32>], aliases: &[Vec<u32>], crew: &crate::crew::Crew) {
        crew.each(classes.len() * 5, &|i| {
            let k = i / 5;
            match i % 5 {
                0 => self.class_cells.carry(k, &classes[k]),
                1 => self.check_cells.carry(k, &classes[k]),
                2 => self.sym_cells.carry(k, &syms[k]),
                3 => self.body_cells.carry(k, &syms[k]),
                _ => self.alias_cells.carry(k, &aliases[k]),
            }
        });
    }

    /// The place of a file in the canonical order (`file_ranks`).
    #[inline]
    pub fn file_rank(&self, f: FileId) -> u32 {
        self.file_ranks.get(f.0 as usize).copied().unwrap_or(f.0)
    }

    /// Where a definition of `file` stands in the canonical order: its file's rank and `start`,
    /// or for one converted from a product its source's rank and its place there.
    #[inline]
    pub fn place(&self, file: FileId, def: Option<crate::ast::DefId>, start: u32) -> (u32, u32) {
        match self.product_place(file, def) {
            Some((source, offset)) => (self.product_sources[source as usize].0, offset),
            None => (self.file_rank(file), start),
        }
    }

    /// The source and offset of a definition converted from a product.
    #[inline]
    pub fn product_place(&self, file: FileId, def: Option<crate::ast::DefId>) -> Option<(u32, u32)> {
        if self.product_places.is_empty() {
            return None;
        }
        self.product_places.get(&(file, def?)).copied()
    }
    /// The package of the object `c` where it is the companion of an opaque type held, as
    /// another module's pickle nests both and scalac places them, by its file's `$package` object:
    /// the package teq's own build makes a class of it in.
    pub fn opaque_companion_package(&self, c: ClassId, interner: &crate::intern::Interner) -> Option<PkgId> {
        let info = self.class(c);
        let Owner::Class(o) = info.owner else { return None };
        let holder = self.class(o);
        let Owner::Package(p) = holder.owner else { return None };
        let companion = info.companion.filter(|&k| self.class(k).kind == ClassKind::Opaque && (self.class(k).owner == Owner::Class(o) || self.class(k).owner == Owner::Package(p)));
        (info.kind == ClassKind::Object && holder.kind == ClassKind::Object && interner.get(holder.name).ends_with("$package") && companion.is_some()).then_some(p)
    }


    /// The tag a name made from a position takes for a definition converted from a product,
    /// the token its producer recorded, and the offset: in the place of the pseudo file's tag
    /// and its line's offset.
    /// The class whose definition places `c` in the output (its name's position, its order): a
    /// local enum's companion made without a definition stands at its enum.
    pub fn placed_class(&self, c: ClassId) -> ClassId {
        let info = self.class(c);
        match (info.def, info.local_module, info.companion) {
            (None, Some(_), Some(e)) => e,
            _ => c,
        }
    }

    pub fn product_position(&self, file: FileId, def: Option<crate::ast::DefId>) -> Option<(u64, u32)> {
        self.product_place(file, def).map(|(source, offset)| (self.product_sources[source as usize].1, offset))
    }

    /// The key of the source a product's pseudo file holds definitions of.
    pub fn product_file_key(&self, file: FileId) -> Option<&str> {
        let &source = self.product_files.get(&file)?;
        Some(self.product_sources[source as usize].2.as_str())
    }

    #[inline]
    pub fn class(&self, c: ClassId) -> ClassRef<'_> {
        let info = self.classes.get(c.0);
        #[cfg(debug_assertions)]
        for t in info.parents.iter().chain(info.base_types.iter().map(|(_, t)| t)).chain(info.underlying.iter()).chain(info.declared_self.iter()).chain(info.this_type.iter()) {
            crate::types::view::origin("a class's info", *t);
        }
        ClassRef { info, cells: &self.class_cells, id: c.0 }
    }
    /// The class's record once its completion is done, `None` before: the cell read before the
    /// record, so that a completion another thread published, its record's version and then its
    /// cell, each with release ordering, is read whole. A record taken before its cell may be the
    /// version from before the completion.
    #[inline]
    pub fn class_done(&self, c: ClassId) -> Option<ClassRef<'_>> {
        if self.class_cells.get(c.0) != Completion::Done {
            return None;
        }
        Some(self.class(c))
    }
    /// The class's record as it is published, for its ids alone (a metadata-only read: the
    /// classes of its base types, its members), which no view translates.
    #[inline]
    pub fn class_raw(&self, c: ClassId) -> &ClassInfo {
        self.classes.raw(c.0)
    }
    #[inline]
    pub fn class_mut(&mut self, c: ClassId) -> ClassMut<'_> {
        ClassMut { info: self.classes.get_mut(c.0), cells: &self.class_cells, id: c.0 }
    }
    #[inline]
    /// The path a value export's forwarder `s` calls its member through, `None` for any other
    /// symbol (`ClassInfo::forwarders`).
    pub fn forward_of(&self, s: SymId) -> Option<Arc<Forward>> {
        // A written definition is no forwarder, which has none.
        let info = self.sym(s);
        if info.def.is_some() {
            return None;
        }
        let forwarders = match info.owner {
            Owner::Class(c) => &self.class(c).forwarders,
            Owner::Package(p) => &self.pkg(p).forwarders,
            Owner::Local => return None,
        };
        forwarders.iter().find(|&&(f, _)| f == s).map(|(_, fwd)| fwd.clone())
    }

    /// Whether `s` is a value export's forwarder (`forward_of` without the record).
    #[inline]
    pub fn is_forwarder(&self, s: SymId) -> bool {
        let info = self.sym(s);
        if info.def.is_some() {
            return false;
        }
        let forwarders = match info.owner {
            Owner::Class(c) => &self.class(c).forwarders,
            Owner::Package(p) => &self.pkg(p).forwarders,
            Owner::Local => return false,
        };
        forwarders.iter().any(|&(f, _)| f == s)
    }

    pub fn sym(&self, s: SymId) -> SymRef<'_> {
        SymRef { info: self.syms.get(s.0), cells: &self.sym_cells, bodies: &self.body_cells, id: s.0 }
    }
    #[inline]
    pub fn sym_mut(&mut self, s: SymId) -> SymMut<'_> {
        SymMut { info: self.syms.get_mut(s.0), cells: &self.sym_cells, id: s.0 }
    }
    /// The alias's record once its completion is done, `None` before, the cell read first
    /// (`class_done`).
    #[inline]
    pub fn alias_done(&self, a: AliasId) -> Option<AliasRef<'_>> {
        if self.alias_cells.get(a.0) != Completion::Done {
            return None;
        }
        Some(self.alias(a))
    }
    #[inline]
    pub fn alias(&self, a: AliasId) -> AliasRef<'_> {
        let info = self.aliases.get(a.0);
        #[cfg(debug_assertions)]
        for t in [info.rhs].into_iter().chain(info.bounds.into_iter().flat_map(|(lo, hi)| [lo, hi])) {
            crate::types::view::origin("an alias's right-hand side or bounds", t);
        }
        AliasRef { info, cells: &self.alias_cells, id: a.0 }
    }
    #[inline]
    pub fn alias_mut(&mut self, a: AliasId) -> AliasMut<'_> {
        AliasMut { info: self.aliases.get_mut(a.0), cells: &self.alias_cells, id: a.0 }
    }
    /// The signature `Worker::sig_of` completed, borrowed from this table alone: for a reader
    /// that goes on reading the worker's other fields meanwhile.
    pub fn sig(&self, s: SymId) -> &MethodSig {
        let info = self.sym(s);
        #[cfg(debug_assertions)]
        if let Some(sig) = &info.info.sig {
            for t in sig.clauses.iter().flat_map(|c| c.params.iter().map(|p| p.ty)).chain([sig.ret]) {
                crate::types::view::origin("a signature read raw (Symbols::sig)", t);
            }
        }
        match &info.info.sig {
            Some(sig) if info.state() != Completion::InProgress || sig.ret != ERROR => sig,
            _ => &ERROR_SIG,
        }
    }
    /// A given, or a Scala 2 implicit definition that the given search treats as one.
    #[inline]
    pub fn is_given(&self, s: SymId) -> bool {
        let info = &self.syms[s.idx()];
        info.kind == SymKind::Given || info.mods & (mods::IMPLICIT | mods::GIVEN) != 0
    }
    /// A Scala 3 given: one of the source, or a local or jar definition with the `given` flag.
    #[inline]
    pub fn is_scala3_given(&self, s: SymId) -> bool {
        let info = &self.syms[s.idx()];
        info.kind == SymKind::Given || info.mods & mods::GIVEN != 0
    }
    /// A Scala 2 implicit definition.
    #[inline]
    pub fn is_scala2_implicit(&self, s: SymId) -> bool {
        self.syms[s.idx()].mods & mods::IMPLICIT != 0
    }
    #[inline]
    pub fn tparam(&self, p: TParamId) -> &TParamInfo {
        let info = self.tparams.get(p.0);
        #[cfg(debug_assertions)]
        for t in [info.upper, info.lower] {
            crate::types::view::origin("a type parameter's bounds", t);
        }
        info
    }
    #[inline]
    /// Whether `c` is one of the parents `Desugar.classDef` gives a case class or object:
    /// `scala.Product`, its parent `scala.Equals`, and `java.io.Serializable`, the std's or a
    /// jar's (the JVM's interfaces list them as scalac's backend does).
    pub fn is_synthetic_parent(&self, interner: &crate::intern::Interner, c: ClassId) -> bool {
        // Each is a trait: a class, the most a test meets, is none of them at once.
        let info = self.class(c);
        if info.kind != ClassKind::Trait {
            return false;
        }
        let Owner::Package(p) = info.owner else { return false };
        let (pkg, name) = (self.pkg(p), interner.get(info.name));
        let top = |q: &PkgInfo, n: &str| interner.get(q.name) == n && q.parent.map_or(false, |r| self.pkg(r).parent.is_none());
        match name {
            "Product" | "Equals" => top(pkg, "scala"),
            "Serializable" => interner.get(pkg.name) == "io" && pkg.parent.map_or(false, |q| top(self.pkg(q), "java")),
            _ => false,
        }
    }

    pub fn pkg(&self, p: PkgId) -> &PkgInfo {
        self.pkgs.get(p.0)
    }

    /// The package `name` of `parent`, made where it is not yet: entered under its scope's key (`scope_key`), the
    /// package keeping `name`, which messages show.
    pub fn sub_pkg(&mut self, interner: &Interner, parent: PkgId, name: Name) -> PkgId {
        let key = self.scope_key(interner, parent, name);
        self.sub_pkg_at(parent, key, name)
    }

    /// `sub_pkg` under `key`, a name already in the scope's key form: a scope key, or a class file's binary
    /// package name, which encoding leaves as it is (dotty's `mangled` of a mangled name).
    pub fn sub_pkg_at(&mut self, parent: PkgId, key: Name, name: Name) -> PkgId {
        if let Some(p) = self.entry_at(parent, key).and_then(|e| e.pkg) {
            return p;
        }
        let id = PkgId(self.pkgs.push(PkgInfo {
            name,
            parent: Some(parent),
            entries: FxMap::default(),
            givens: Vec::new(),
            export_files: Vec::new(),
            forwarders_done: false,
            forwarders: Vec::new(),
            package_object: None,
            package_objects: Vec::new(),
            conflicts: Vec::new(),
            conflict_warning: None,
        }));
        self.enter_at(parent, key).pkg = Some(id);
        id
    }
    /// The key of package `p`'s scope that a class, an object or a package named `name` stands under, the one
    /// policy every entry of one and every lookup of one goes through (`scoped`, `entry_named`, `type_named`,
    /// `has_named`, `sub_pkg`, `enter_scoped`). Where the scope encodes its keys (`encodes_keys`) it is the encoded
    /// name, as dotty keeps the entries of a package its class path loads, and looks them up, by `name.mangled`
    /// (`SymbolLoaders.PackageScope`, SymbolLoaders.scala 250–263; `SimpleName.mangle` encodes and never decodes):
    /// `` `x-y` `` and `x$minusy` are one entry, `$u0041` is no other than its own. Elsewhere it is `name` itself.
    /// A top-level value, method, given or type alias is the package object's member in dotty, whose scope keeps
    /// the spelling: it stands under `name` whatever its package. Each name's encoded form is read once
    /// (`Interner::encoded`), so a key is a load and an entry one lookup.
    #[inline(always)]
    pub fn scope_key(&self, interner: &Interner, p: PkgId, name: Name) -> Name {
        if !Self::encodes_keys(p) {
            return name;
        }
        interner.encoded(name)
    }

    /// Whether package `p`'s scope keys its classes, objects and packages by their encoded names: the root
    /// package's, which holds the empty package's members too. dotty keys every package its class path loads so
    /// (SymbolLoaders.scala 347, 384); teq's other packages keep the spelling, a package defined in source alone
    /// as dotty's plain scope does.
    #[inline(always)]
    fn encodes_keys(p: PkgId) -> bool {
        p == ROOT_PKG
    }

    /// The entry of package `p` under `key`, a name already in the scope's key form: a scope key (`scope_key`), or
    /// a class file's binary name, which encoding leaves as it is.
    #[inline(always)]
    pub fn entry_at(&self, p: PkgId, key: Name) -> Option<&PkgEntry> {
        self.pkg(p).entries.get(&key)
    }

    /// Whether package `p` has a member named `name` in either scope (`entry_named`), read without a merged view.
    #[inline(always)]
    pub fn has_named(&self, interner: &Interner, p: PkgId, name: Name) -> bool {
        if !Self::encodes_keys(p) {
            return self.entry_at(p, name).is_some_and(PkgEntry::any);
        }
        let key = self.scope_key(interner, p, name);
        self.entry_at(p, key).is_some_and(PkgEntry::any) || (key != name && self.entry_at(p, name).is_some_and(PkgEntry::any))
    }

    /// The class or the type alias named `name` of package `p`, each from its scope (`entry_named`), read without
    /// a merged view.
    #[inline(always)]
    pub fn type_named(&self, interner: &Interner, p: PkgId, name: Name) -> (Option<ClassId>, Option<AliasId>) {
        let key = self.scope_key(interner, p, name);
        let keyed = self.entry_at(p, key);
        if key == name {
            return keyed.map_or((None, None), |e| (e.class, e.alias));
        }
        (keyed.and_then(|e| e.class), self.entry_at(p, name).and_then(|e| e.alias))
    }

    /// The entry of package `p` that holds its top-level value, method, given, type alias or extensions named
    /// `name`: the package object's scope, which keeps the spelling (`scope_key`).
    #[inline(always)]
    pub fn package_object_entry(&self, p: PkgId, name: Name) -> Option<&PkgEntry> {
        self.pkg(p).entries.get(&name)
    }

    /// The entry of package `p` that holds its class, object or package named `name` (`scope_key`).
    #[inline(always)]
    pub fn scoped(&self, interner: &Interner, p: PkgId, name: Name) -> Option<&PkgEntry> {
        self.entry_at(p, self.scope_key(interner, p, name))
    }

    /// The members of package `p` named `name`, each from the scope it stands in: its class, object and package
    /// under the scope's key (`scope_key`); its top-level value, method, given, type alias and extensions under
    /// `name`. One entry where the key is the name.
    #[inline(always)]
    pub fn entry_named(&self, interner: &Interner, p: PkgId, name: Name) -> Option<std::borrow::Cow<'_, PkgEntry>> {
        let key = self.scope_key(interner, p, name);
        if key == name {
            return self.entry_at(p, name).map(std::borrow::Cow::Borrowed);
        }
        self.entry_merged(p, name, key)
    }

    /// The entry of package `p` under `key` to write, made where it is not yet: `entry_at`'s.
    #[inline(always)]
    pub fn enter_at(&mut self, p: PkgId, key: Name) -> &mut PkgEntry {
        self.pkgs[p.idx()].entries.entry(key).or_default()
    }

    /// The entry of package `p` under `key` to write, where there is one: `entry_at`'s.
    #[inline(always)]
    pub fn entry_at_mut(&mut self, p: PkgId, key: Name) -> Option<&mut PkgEntry> {
        self.pkgs[p.idx()].entries.get_mut(&key)
    }

    /// The entry of package `p` to enter its class, object or package named `name` in, made where it is not yet:
    /// `scoped`'s.
    #[inline(always)]
    pub fn enter_scoped(&mut self, interner: &Interner, p: PkgId, name: Name) -> &mut PkgEntry {
        let key = self.scope_key(interner, p, name);
        self.enter_at(p, key)
    }

    /// The entry of package `p` to enter its top-level value, method, given, type alias or extension named `name`
    /// in, made where it is not yet: `package_object_entry`'s.
    #[inline(always)]
    pub fn enter_package_object(&mut self, p: PkgId, name: Name) -> &mut PkgEntry {
        self.enter_at(p, name)
    }

    /// `package_object_entry`'s entry to write, where there is one.
    #[inline(always)]
    pub fn package_object_entry_mut(&mut self, p: PkgId, name: Name) -> Option<&mut PkgEntry> {
        self.entry_at_mut(p, name)
    }

    /// The members of package `p` by their names, as dotty lists a scope's symbols: each entry under its key,
    /// which is its members' spelling, but for an entry of the root package whose class, object or package is
    /// keyed by an encoded name not its own (`scope_key`): that member under its spelling, and the package
    /// object's members the entry holds, spelt as the key, under the key apart (`members_split`). What lists a
    /// package's members by name reads them so: completions, wildcard exports, the jar's shapes.
    pub fn members(&self, p: PkgId) -> impl Iterator<Item = (Name, std::borrow::Cow<'_, PkgEntry>)> + '_ {
        self.pkg(p).entries.iter().flat_map(move |(&key, e)| {
            let spelt = if Self::encodes_keys(p) { self.scope_spelling(e).filter(|&n| n != key) } else { None };
            match spelt {
                None => [Some((key, std::borrow::Cow::Borrowed(e))), None],
                Some(n) => self.members_split(key, n, e),
            }
            .into_iter()
            .flatten()
        })
    }

    /// The names of package `p`'s top-level extensions: members of the package object, whose scope keeps the
    /// spelling (`package_object_entry`), so each entry's key is their name.
    pub fn extension_names(&self, p: PkgId) -> impl Iterator<Item = Name> + '_ {
        self.pkg(p).entries.iter().filter(|(_, e)| !e.extensions.is_empty()).map(|(&n, _)| n)
    }

    /// The name entry `e`'s class, object or package was entered by, the package scope's member of it.
    fn scope_spelling(&self, e: &PkgEntry) -> Option<Name> {
        let object = e.term.filter(|&t| matches!(self.sym(t).kind, SymKind::Object(_)));
        e.class.map(|c| self.class(c).name).or(e.pkg.map(|q| self.pkg(q).name)).or(object.map(|t| self.sym(t).name))
    }

    /// `members` of an entry keyed by `key`, the encoded form of its class's, object's or package's name `spelt`.
    #[cold]
    #[inline(never)]
    fn members_split<'s>(&'s self, key: Name, spelt: Name, e: &PkgEntry) -> [Option<(Name, std::borrow::Cow<'s, PkgEntry>)>; 2] {
        let object = e.term.filter(|&t| matches!(self.sym(t).kind, SymKind::Object(_)));
        let scope = PkgEntry { term: object, class: e.class, alias: None, pkg: e.pkg, extensions: Vec::new() };
        let own = PkgEntry { term: e.term.filter(|_| object.is_none()), class: None, alias: e.alias, pkg: None, extensions: e.extensions.clone() };
        let any = own.term.is_some() || own.alias.is_some() || !own.extensions.is_empty();
        [Some((spelt, std::borrow::Cow::Owned(scope))), any.then(|| (key, std::borrow::Cow::Owned(own)))]
    }

    /// `entry_named` where the key is not the name: the two entries' members merged.
    #[cold]
    #[inline(never)]
    fn entry_merged(&self, p: PkgId, name: Name, key: Name) -> Option<std::borrow::Cow<'_, PkgEntry>> {
        let spelt = self.entry_at(p, name);
        let keyed = self.entry_at(p, key);
        if spelt.is_none() && keyed.is_none() {
            return None;
        }
        let object = keyed.and_then(|e| e.term).filter(|&t| matches!(self.sym(t).kind, SymKind::Object(_)));
        Some(std::borrow::Cow::Owned(PkgEntry {
            term: spelt.and_then(|e| e.term).or(object),
            class: keyed.and_then(|e| e.class),
            alias: spelt.and_then(|e| e.alias),
            pkg: keyed.and_then(|e| e.pkg),
            extensions: spelt.map_or_else(Vec::new, |e| e.extensions.clone()),
        }))
    }



    pub fn new_class(
        &mut self,
        name: Name,
        kind: ClassKind,
        mods: Mods,
        owner: Owner,
        file: FileId,
        def: Option<DefId>,
        span: Span,
    ) -> ClassId {
        ClassId(self.classes.push(ClassInfo {
            name,
            kind,
            mods,
            owner,
            file,
            def,
            span,
            tparams: Vec::new(),
            parents: Vec::new(),
            superclass: None,
            subclasses: Vec::new(),
            members: FxMap::default(),
            member_order: Vec::new(),
            names_mask: 0,
            nested: FxMap::default(),
            type_aliases: FxMap::default(),
            type_order: Vec::new(),
            companion: None,
            module_sym: None,
            children: Vec::new(),
            ctor: Vec::new(),
            ctor_syms: Vec::new(),
            selectors: Vec::new(),
            base_types: Vec::new(),
            ordinal: 0,
            underlying: None,
            underlying_js: false,
            object_function: false,
            function_interface: None,
            extensions: Vec::new(),
            givens: Vec::new(),
            singleton: None,
            local_module: None,
            inner_object: None,
            stateful: false,
            js_exports: false,
            desugared_parents: 0,
            rule_prefix: 0,
            post_typer_bases: 0,
            parent_failed: false,
            dropped: false,
            has_exports: false,
            forwarders_made: false,
            self_alias: crate::names::EMPTY,
            has_imports: false,
            has_statements: false,
            read_no_inits: false,
            read_ctor_stable: false,
            no_inits_recorded: 0,
            completion_noted: false,
            replaced: false,
            synthetic_companion: false,
            js: JsKind::Scala,
            js_binding: None,
            has_overloads: false,
            named_for_output: false,
            made_at: None,
            placed_at: None,
            value_class: false,
            ctors: Vec::new(),
            primary_ctor: None,
            declared_self: None,
            this_type: None,
            inherits_types: false,
            inherits_exports: false,
            no_inherited_extensions: false,
            meets_in_bases: false,
            tparams_made: false,
            made_companion: false,
            getter_members: false,
            forwarders: Vec::new(),
        }))
    }

    pub fn new_sym(
        &mut self,
        name: Name,
        kind: SymKind,
        mods: Mods,
        owner: Owner,
        file: FileId,
        def: Option<DefId>,
        span: Span,
    ) -> SymId {
        SymId(self.syms.push(SymInfo {
            name,
            kind,
            mods,
            owner,
            file,
            def,
            span,
            sig: None,
            is_extension: false,
            ext_tparams: 0,
            ext_clauses: 0,
            intrinsic: None,
            js_import: None,
            js_global: None,
            js_name: None,
            js_bracket: false,
            js_symbol: false,
            needs_accessor: false,
            needs_setter: false,
            scoped_private: false,
            overridden_by_param: false,
            stable: false,
            declared_alias_id: 0,
            is_main: false,
            impl_class: None,
            by_name: false,
            java_defined: false,
            jvm_evidence: false,
            std_evidence: false,
            erased_tags: 0,
            meets_inherited: false,
            merge_pending: false,
            superseded: false,
            alternative: false,
            unchecked_override: false,
            initialising: false,
            synthetic: false,
            default_getter: false,
            dispatch: Dispatch::UNKNOWN,
            flags: 0,
        }))
    }

    /// Of the declarations of one member in a class's bases, in linearisation order with whether
    /// each has a body, the one that is the class's member, as dotty's `membersNamed` and
    /// `Denotations.mergeSingleDenot` choose it: a declaration another declaring base derives from
    /// is overridden by that one, and of those left the first concrete one wins. None where those
    /// left are abstract: a trait's abstract redeclaration of `toString` over another trait's body
    /// leaves the class `Object`'s method (`MixinOps.isInImplementingClass` writes no forwarder).
    pub fn member_declaration(&self, declared: &[(ClassId, bool)]) -> Option<ClassId> {
        let derives = |o: ClassId, b: ClassId| o != b && self.class(o).base_types.iter().any(|&(x, _)| x == b);
        let overridden = |b: ClassId| declared.iter().any(|&(o, _)| derives(o, b));
        declared.iter().find(|&&(b, concrete)| concrete && !overridden(b)).map(|&(b, _)| b)
    }

    /// An inheritable getter of the same name as `member` declared in `class`.
    pub fn getter_in(&self, class: ClassId, member: SymId) -> Option<SymId> {
        let &entry = self.class(class).members.get(&self.sym(member).name)?;
        self.alternatives(entry).unwrap_or(&[entry]).iter().copied().find(|&s| {
            let info = self.sym(s);
            info.owner == Owner::Class(class) && (info.mods & crate::ast::mods::PRIVATE == 0 || info.scoped_private)
                && !info.is_extension && matches!(info.kind, SymKind::Def | SymKind::Val | SymKind::Var | SymKind::Param)
                && info.sig.as_ref().is_some_and(|sig| sig.clauses.iter().all(|cl| cl.params.is_empty()))
        })
    }

    /// The name under which the output defines and calls `s`: its own, unless it is an
    /// alternative of an overloaded method.
    #[inline]
    pub fn dispatch_name(&self, s: SymId) -> Name {
        let info = &self.syms[s.idx()];
        info.dispatch.name().unwrap_or(info.name)
    }

    /// dotty's `fullName` of a class: its owners' names outermost first, joined by `.`, an
    /// object's class with its `$` (`pk.O$.E`), as a message names an enum.
    pub fn scala_full_name(&self, interner: &crate::intern::Interner, c: ClassId) -> String {
        let info = self.class(c);
        let module = info.kind == ClassKind::Object || info.inner_object.is_some() || info.local_module.is_some();
        let own = format!("{}{}", interner.get(info.name), if module { "$" } else { "" });
        match info.owner {
            Owner::Class(o) => format!("{}.{}", self.scala_full_name(interner, o), own),
            Owner::Package(p) => {
                let mut segs = Vec::new();
                let mut at = Some(p);
                while let Some(k) = at.filter(|&k| k != ROOT_PKG) {
                    segs.push(interner.get(self.pkg(k).name).to_string());
                    at = self.pkg(k).parent;
                }
                segs.reverse();
                segs.push(own);
                segs.join(".")
            }
            Owner::Local => own,
        }
    }

    /// The proxy dotty's `MainProxies` makes of a `@main` method that takes parameters other than one
    /// `String*` (`parser::add_main_proxies`): `<name>$main(args: Array[String])` in its package, which runs
    /// in the method's place as the entry point.
    pub fn main_adapter(&self, interner: &crate::intern::Interner, main: SymId) -> Option<SymId> {
        let info = self.sym(main);
        if !info.is_main {
            return None;
        }
        // A method of an object has its proxy at the level of the object's package.
        let mut owner = info.owner;
        while let Owner::Class(c) = owner {
            owner = self.class(c).owner;
        }
        let Owner::Package(p) = owner else { return None };
        let name = interner.lookup(&format!("{}$main", interner.get(info.name)))?;
        self.package_object_entry(p, name).and_then(|e| e.term)
    }

    /// The given whose one instance the class `c` is where that instance is a static module:
    /// a given object (no parameters, a class of its own) of a package or of objects, which dotty
    /// classifies as static (`LazyVals` 74-105) and makes as a module, published before its body
    /// runs (`MODULE$` on the JVM, the module's instance on JavaScript). One of a class or trait
    /// instance or of a block keeps the lazy semantics of its owner.
    pub fn static_given_object(&self, c: ClassId) -> Option<SymId> {
        let info = self.class(c);
        if info.kind != ClassKind::GivenImpl {
            return None;
        }
        let mut at = info.owner;
        let given = match info.owner {
            Owner::Package(p) => self.package_object_entry(p, info.name).and_then(|e| e.term),
            Owner::Class(o) => self.class(o).members.get(&info.name).copied(),
            Owner::Local => None,
        }?;
        while let Owner::Class(o) = at {
            if self.class(o).kind != ClassKind::Object {
                return None;
            }
            at = self.class(o).owner;
        }
        if at == Owner::Local {
            return None;
        }
        let g = self.sym(given);
        let parameterless = g.sig.as_ref().map_or(false, |s| s.tparams.is_empty() && s.clauses.is_empty());
        (g.kind == SymKind::Given && g.impl_class == Some(c) && parameterless).then_some(given)
    }

    /// Whether the class `c` declares its methods' default getters as members, of the DefaultGetter name kind
    /// (`SymInfo::default_getter`), and holds no record of their defaults: a class converted from a pickled body (a
    /// local class, and a class, trait or object within one, however deep). The converter's members of such a class
    /// (`conv_def`'s `member`) keep the pickle's HASDEFAULT and carry the getter's kind; the namer records the class
    /// here as it enters such a getter, and the interpreter's adapter, JavaScript's reach and naming and the TASTy
    /// writer ask it. A class the source defines, or a loaded top-level class, keeps its defaults' records.
    pub fn declares_getter_members(&self, c: ClassId) -> bool {
        self.class(c).getter_members
    }

    /// The method and parameter index (counted across the clauses from 0) whose default the member `s` is the getter
    /// of, where its name is of the DefaultGetter kind (`SymInfo::default_getter`): that kind's name is written
    /// `{m}$default${i + 1}` (`TName::DefaultGetter`), which gives the two back. A member without the mark, one a
    /// program spells so, is none.
    pub fn getter_mark(&self, interner: &crate::intern::Interner, s: SymId) -> Option<(Name, u32)> {
        let info = self.sym(s);
        if !info.default_getter {
            return None;
        }
        let (method, n) = interner.get(info.name).rsplit_once("$default$")?;
        let index = n.parse::<u32>().ok()?.checked_sub(1)?;
        Some((interner.lookup(method)?, index))
    }

    /// The getter member of class `c` of the default of its method `method`'s parameter `index` (counted across the
    /// clauses from 0), where `c` declares its getters as members: the member marked the getter of that method and
    /// index (`Symbols::getter_mark`), never one spelled so.
    pub fn getter_member(&self, interner: &crate::intern::Interner, c: ClassId, method: Name, index: u32) -> Option<SymId> {
        if !self.declares_getter_members(c) {
            return None;
        }
        let info = self.class(c);
        info.member_order.iter().copied().find(|&s| self.getter_mark(interner, s) == Some((method, index)))
    }

    /// The method whose default the getter member `g` of class `c` is, and the parameter's place: the alternative of
    /// the method its name's kind names whose parameter there has the default, as only one may
    /// (`Symbols::getter_member`'s inverse). A mixing class's forwarder of a local trait's getter, which bears the
    /// getter's mark (`Worker::trait_forwarder`), answers with the method of the first of the class's bases that
    /// declares that getter: every name of the getter, its definition's, the forwarder's and each call's, is that
    /// method's (`getter_name` on JavaScript).
    pub fn getter_method(&self, interner: &crate::intern::Interner, c: ClassId, g: SymId) -> Option<(SymId, usize)> {
        let (method, i) = self.getter_mark(interner, g)?;
        if self.getter_member(interner, c, method, i).is_some_and(|x| x != g) {
            return None;
        }
        // The class itself first, then its bases in linearisation order.
        for &(k, _) in &self.class(c).base_types {
            if self.getter_member(interner, k, method, i).is_none() {
                continue;
            }
            let Some(&m) = self.class(k).members.get(&method) else { continue };
            let alternatives = self.alternatives(m).map_or_else(|| vec![m], |a| a.to_vec());
            let declared = alternatives.into_iter().find(|&a| {
                self.sym(a).owner == Owner::Class(k) && self.sym(a).sig.as_ref().and_then(|sig| sig.clauses.iter().flat_map(|cl| cl.params.iter()).nth(i as usize)).is_some_and(|p| p.has_default)
            });
            if let Some(a) = declared {
                return Some((a, i as usize));
            }
        }
        None
    }

    /// The alternatives `s` stands for when it is the entry of an overloaded name.
    #[inline]
    pub fn alternatives(&self, s: SymId) -> Option<&[SymId]> {
        match self.syms[s.idx()].kind {
            SymKind::Overloaded(i) => Some(&self.overloads[i as usize].1),
            _ => None,
        }
    }

    /// An entry that stands for `alts`, registered nowhere.
    pub fn new_overloaded(&mut self, like: SymId, owner: Owner, alts: Vec<SymId>) -> SymId {
        let (name, file, span) = {
            let s = self.sym(like);
            (s.name, s.file, s.span)
        };
        let index = self.overloads.push((SymId(0), Vec::new()));
        let set = self.new_sym(name, SymKind::Overloaded(index), 0, owner, file, None, span);
        if let Owner::Class(c) = owner {
            self.classes[c.idx()].has_overloads = true;
        }
        for &a in &alts {
            if !self.sym(a).alternative {
                self.sym_mut(a).alternative = true;
            }
        }
        *self.overloads.get_mut(index) = (set, alts);
        let mut info = self.sym_mut(set);
        info.sig = Some(Arc::new(MethodSig::value(ERROR)));
        info.state().done_fresh();
        set
    }

    /// An overloaded set of members that are not alternatives of one class (an intersection's
    /// members kept apart, dotty's `MultiDenotation`): neither its alternatives nor their owner
    /// are marked as overloaded, and the passes over the sets pass it by (`superseded`), so that
    /// how they are named and dispatched stays their classes' whatever a selection meets.
    pub fn new_overloaded_view(&mut self, like: SymId, owner: Owner, alts: Vec<SymId>) -> SymId {
        let (name, file, span) = {
            let s = self.sym(like);
            (s.name, s.file, s.span)
        };
        let index = self.overloads.push((SymId(0), Vec::new()));
        let set = self.new_sym(name, SymKind::Overloaded(index), 0, owner, file, None, span);
        *self.overloads.get_mut(index) = (set, alts);
        let mut info = self.sym_mut(set);
        info.superseded = true;
        info.sig = Some(Arc::new(MethodSig::value(ERROR)));
        info.state().done_fresh();
        set
    }

    pub fn new_tparam(&mut self, name: Name, variance: i8) -> TParamId {
        TParamId(self.tparams.push(TParamInfo { upper_through_alias: false, name, variance, arity: 0, upper: ANY, lower: NOTHING, hk_variances: Box::new([]), declared_upper: NO_TYPE }))
    }

    /// Whether `s` is a member of a JS type, whose members are plain JS properties and methods.
    pub fn js_member(&self, s: SymId) -> bool {
        match self.sym(s).owner {
            Owner::Class(c) => self.class(c).js != JsKind::Scala,
            _ => false,
        }
    }

    /// The JavaScript name of a member of a JS type: the `@JSName` or the source name.
    pub fn js_member_name(&self, s: SymId) -> Name {
        let info = self.sym(s);
        info.js_name.unwrap_or(info.name)
    }

    /// The type of `this` inside `c`: its own type, and the self type it declares.
    #[inline]
    pub fn this_type(&self, c: ClassId) -> TypeId {
        let info = self.class(c);
        info.this_type.unwrap_or_else(|| info.base_types.first().map_or(ERROR, |&(_, t)| t))
    }

    pub fn add_member(&mut self, c: ClassId, s: SymId) {
        let name = self.syms[s.idx()].name;
        let info = &mut self.classes[c.idx()];
        info.members.insert(name, s);
        info.member_order.push(s);
        info.names_mask |= name_bit(name);
    }

    /// Notes a name `c`'s table or extensions gained otherwise than by `add_member`.
    pub fn note_member_name(&mut self, c: ClassId, name: Name) {
        self.classes[c.idx()].names_mask |= name_bit(name);
    }

    /// Whether a private member `name` of `c` would share its run-time name with a member of a
    /// class or trait above `c` or of a class below it: all of them belong to the one instance,
    /// so a backend names such a member apart. A trait's private is named apart always: the
    /// classes mixing it in, and the traits beside it there, are no list kept (scalac's
    /// `makeNotPrivate` names a trait's private it opens by its trait, `S$$h`).
    pub fn private_name_clashes(&self, c: ClassId, name: Name) -> bool {
        let info = self.class(c);
        if info.kind == ClassKind::Trait {
            return true;
        }
        if info.base_types.len() <= 1 && info.subclasses.is_empty() {
            return false;
        }
        let defines = |k: ClassId| k != c && self.class(k).members.contains_key(&name);
        if info.base_types.iter().any(|&(b, _)| defines(b)) {
            return true;
        }
        let mut below: Vec<ClassId> = info.subclasses.clone();
        while let Some(d) = below.pop() {
            let sub = self.class(d);
            if sub.base_types.iter().any(|&(b, _)| defines(b)) {
                return true;
            }
            below.extend_from_slice(&sub.subclasses);
        }
        false
    }

    /// `SymDenotation.isEffectivelyFinal` (SymDenotations.scala 1236-1245), a member nothing can
    /// override: final or private, an inline member not deferred, a Java value that is no method, a
    /// constructor, or one not deferred whose owner is no extensible class (a local or top-level
    /// definition's none). Private is dotty's flag, which a qualified private member (`private[p]`,
    /// its `privateWithin`, teq's `scoped_private`) does not have. TailRec's self tail calls, the
    /// constructor's reads of its parameters (`Constructors.intoConstr`) and the import checks read it.
    pub fn is_effectively_final(&self, s: SymId) -> bool {
        let info = self.sym(s);
        let deferred = info.mods & (mods::DEFERRED | mods::ABSTRACT) != 0;
        if info.mods & mods::FINAL != 0 || (info.mods & mods::PRIVATE != 0 && !info.scoped_private) {
            return true;
        }
        if info.mods & mods::INLINE != 0 && !deferred {
            return true;
        }
        if info.java_defined && info.kind != SymKind::Def {
            return true;
        }
        if info.name == crate::names::INIT {
            return true;
        }
        let extensible = match info.owner {
            Owner::Class(c) => self.is_extensible_class(c),
            _ => false,
        };
        !deferred && !extensible
    }

    /// `isExtensibleClass`: a class, neither final, an object nor anonymous (a given's class and an
    /// enum case's are final).
    pub fn is_extensible_class(&self, c: ClassId) -> bool {
        let k = self.class(c);
        !matches!(k.kind, ClassKind::Object | ClassKind::Anon | ClassKind::GivenImpl | ClassKind::EnumCase) && k.mods & mods::FINAL == 0
    }
}

impl crate::arena::Record for SymInfo {}

impl crate::arena::Record for ClassInfo {}

impl crate::arena::Record for AliasInfo {}

impl crate::arena::Record for TParamInfo {}

/// The types a record of the symbols' tables holds, visited and mapped in one order: what a
/// worker's view translates (`Symbols::view_records`), a publication exports and the checks
/// look at.
pub trait RecordTypes: Clone {
    /// What the record is, as the checks name it.
    const WHAT: &'static str;
    fn each_type(&self, f: &mut dyn FnMut(TypeId));
    fn map_types(&mut self, f: &mut dyn FnMut(TypeId) -> TypeId);

    /// What a copy of the record holds on the heap, its vectors' and tables' allocations, which a
    /// view's copy costs beside the record itself (estimated from their capacities).
    fn heap_bytes(&self) -> usize;

    /// A copy's bytes: the record and its heap.
    fn copy_bytes(&self) -> usize {
        std::mem::size_of::<Self>() + self.heap_bytes()
    }

    /// The record in the view of the worker on this thread: `None` where each of its types is
    /// the worker's canonical one already (the record is read as it is), else the copy with
    /// its types imported. The types handed over are checked in the assertion-enabled builds,
    /// once per version (`RecordView`).
    fn in_worker_view(&self) -> Option<Self> {
        TypeStore::worker_import(|v| self.translated(&mut |t| v.import(t), &mut |t| v.handed(Self::WHAT, t))).flatten()
    }

    /// A peer's record in the view of the loader's lock holder on this thread, the base: `None`
    /// where each of its types is the base's, else the copy with its types exported.
    fn in_holder_view(&self) -> Option<Self> {
        TypeStore::holder_export(|v| self.translated(&mut |t| v.export(t), &mut |t| v.handed(Self::WHAT, t))).flatten()
    }

    /// The record with each type through `f`, `None` where none moves; each type handed over
    /// through `handed`.
    fn translated(&self, f: &mut dyn FnMut(TypeId) -> TypeId, handed: &mut dyn FnMut(TypeId)) -> Option<Self> {
        let mut moved = false;
        self.each_type(&mut |t| moved |= f(t) != t);
        let copy = moved.then(|| {
            let mut copy = self.clone();
            copy.map_types(f);
            copy
        });
        copy.as_ref().unwrap_or(self).each_type(handed);
        copy
    }
}

pub(crate) fn sig_each_type(sig: &MethodSig, f: &mut dyn FnMut(TypeId)) {
    for c in &sig.clauses {
        for p in &c.params {
            f(p.ty);
        }
    }
    f(sig.ret);
    if sig.declared != NO_TYPE {
        f(sig.declared);
    }
}

/// A declared view (`MethodSig::declared`, `TParamInfo::declared_upper`, `AliasInfo::declared_rhs`) with
/// the aliases it names expanded to their declared right-hand sides over its arguments: the type
/// dotty's `TypeErasure` reads the declaration as (`OrType`'s `erasedLub`, `erasePair`'s
/// `tupleArity`), which the JVM's erasure and the override checks' signatures read. A union or an
/// intersection the substitution leaves alone stays as written (`V | V`, raw); one whose operands it
/// changes is made again as the store makes it, dotty's `derivedOrType`, `OrType.make` (`A | A`
/// over `V` is `V`); a refinement keeps its members over its parent's expansion.
pub fn expand_declared(syms: &Symbols, types: &TypeStore, t: TypeId) -> TypeId {
    fn go(syms: &Symbols, types: &TypeStore, t: TypeId, env: &[(TParamId, TypeId)]) -> TypeId {
        match types.get(t) {
            Type::Alias(a, args) if syms.aliases[a.idx()].declared_rhs != NO_TYPE => {
                let info = &syms.aliases[a.idx()];
                let bound: Vec<(TParamId, TypeId)> = info.tparams.iter().copied().zip(types.items(args).iter().map(|&x| go(syms, types, x, env))).collect();
                go(syms, types, info.declared_rhs, &bound)
            }
            Type::Param(p) => env.iter().find(|&&(q, _)| q == p).map_or(t, |&(_, x)| x),
            Type::Union(a, b, k) => match (go(syms, types, a, env), go(syms, types, b, env)) {
                (x, y) if (x, y) == (a, b) => t,
                (x, y) => types.union_as(k, x, y),
            },
            Type::Inter(a, b) => match (go(syms, types, a, env), go(syms, types, b, env)) {
                (x, y) if (x, y) == (a, b) => t,
                (x, y) => types.inter(x, y),
            },
            Type::Refined(p, r) => match go(syms, types, p, env) {
                x if x == p => t,
                x => types.mk(Type::Refined(x, r)),
            },
            Type::Class(c, args) if args != EMPTY_LIST => {
                let items = types.items(args).to_vec();
                let mapped: Vec<TypeId> = items.iter().map(|&x| go(syms, types, x, env)).collect();
                if mapped == items { t } else { types.class(c, &mapped) }
            }
            _ => t,
        }
    }
    go(syms, types, t, &[])
}

/// The signature with each type through `f`, the same `Arc` where none moves.
pub fn sig_mapped(sig: &Arc<MethodSig>, f: &mut dyn FnMut(TypeId) -> TypeId) -> Arc<MethodSig> {
    let mut copy: Option<MethodSig> = None;
    for (i, c) in sig.clauses.iter().enumerate() {
        for (j, p) in c.params.iter().enumerate() {
            let t = f(p.ty);
            if t != p.ty {
                copy.get_or_insert_with(|| (**sig).clone()).clauses[i].params[j].ty = t;
            }
        }
    }
    let ret = f(sig.ret);
    if ret != sig.ret {
        copy.get_or_insert_with(|| (**sig).clone()).ret = ret;
    }
    if sig.declared != NO_TYPE {
        let declared = f(sig.declared);
        if declared != sig.declared {
            copy.get_or_insert_with(|| (**sig).clone()).declared = declared;
        }
    }
    copy.map_or_else(|| sig.clone(), Arc::new)
}

fn sig_bytes(sig: &MethodSig) -> usize {
    std::mem::size_of::<MethodSig>() + sig.tparams.capacity() * 4 + sig.clauses.capacity() * std::mem::size_of::<ClauseSig>() + sig.clauses.iter().map(|c| c.params.capacity() * std::mem::size_of::<ParamSig>()).sum::<usize>()
}

/// A hash map's allocation from its capacity: its entries and a control byte each.
fn map_bytes<K, V>(m: &FxMap<K, V>) -> usize {
    m.capacity() * (std::mem::size_of::<(K, V)>() + 1)
}

impl RecordTypes for SymInfo {
    const WHAT: &'static str = "a signature (Symbols::sym)";
    fn heap_bytes(&self) -> usize {
        self.sig.as_deref().map_or(0, sig_bytes)
    }
    fn each_type(&self, f: &mut dyn FnMut(TypeId)) {
        if let Some(sig) = &self.sig {
            sig_each_type(sig, f);
        }
    }
    fn map_types(&mut self, f: &mut dyn FnMut(TypeId) -> TypeId) {
        if let Some(sig) = &self.sig {
            self.sig = Some(sig_mapped(sig, f));
        }
    }
}

impl RecordTypes for ClassInfo {
    const WHAT: &'static str = "a class's info (Symbols::class)";
    fn heap_bytes(&self) -> usize {
        let ids = self.tparams.capacity() + self.subclasses.capacity() + self.member_order.capacity() + self.children.capacity() + self.extensions.capacity() + self.givens.capacity() + self.ctors.capacity();
        ids * 4
            + self.parents.capacity() * 4
            + self.base_types.capacity() * 8
            + self.ctor.capacity() * std::mem::size_of::<ClauseSig>()
            + self.ctor.iter().map(|c| c.params.capacity() * std::mem::size_of::<ParamSig>()).sum::<usize>()
            + self.ctor_syms.capacity() * std::mem::size_of::<Vec<SymId>>()
            + self.ctor_syms.iter().map(|v| v.capacity() * 4).sum::<usize>()
            + self.selectors.capacity() * std::mem::size_of::<Option<SymId>>()
            + map_bytes(&self.members)
            + map_bytes(&self.nested)
            + map_bytes(&self.type_aliases)
    }
    fn each_type(&self, f: &mut dyn FnMut(TypeId)) {
        self.parents.iter().for_each(|&t| f(t));
        self.base_types.iter().for_each(|&(_, t)| f(t));
        self.underlying.iter().chain(self.declared_self.iter()).chain(self.this_type.iter()).for_each(|&t| f(t));
        self.ctor.iter().flat_map(|c| c.params.iter()).for_each(|p| f(p.ty));
    }
    fn map_types(&mut self, f: &mut dyn FnMut(TypeId) -> TypeId) {
        self.parents.iter_mut().for_each(|t| *t = f(*t));
        self.base_types.iter_mut().for_each(|(_, t)| *t = f(*t));
        self.underlying.iter_mut().chain(self.declared_self.iter_mut()).chain(self.this_type.iter_mut()).for_each(|t| *t = f(*t));
        self.ctor.iter_mut().flat_map(|c| c.params.iter_mut()).for_each(|p| p.ty = f(p.ty));
    }
}

impl RecordTypes for TParamInfo {
    const WHAT: &'static str = "a type parameter's bounds (Symbols::tparam)";
    fn heap_bytes(&self) -> usize {
        self.hk_variances.len()
    }
    fn each_type(&self, f: &mut dyn FnMut(TypeId)) {
        f(self.upper);
        f(self.lower);
        if self.declared_upper != NO_TYPE {
            f(self.declared_upper);
        }
    }
    fn map_types(&mut self, f: &mut dyn FnMut(TypeId) -> TypeId) {
        self.upper = f(self.upper);
        self.lower = f(self.lower);
        if self.declared_upper != NO_TYPE {
            self.declared_upper = f(self.declared_upper);
        }
    }
}

impl RecordTypes for AliasInfo {
    const WHAT: &'static str = "an alias's right-hand side or bounds (Symbols::alias)";
    fn heap_bytes(&self) -> usize {
        self.tparams.capacity() * 4
    }
    fn each_type(&self, f: &mut dyn FnMut(TypeId)) {
        f(self.rhs);
        if let Some((lo, hi)) = self.bounds {
            f(lo);
            f(hi);
        }
        if self.declared_rhs != NO_TYPE {
            f(self.declared_rhs);
        }
    }
    fn map_types(&mut self, f: &mut dyn FnMut(TypeId) -> TypeId) {
        self.rhs = f(self.rhs);
        if let Some((lo, hi)) = self.bounds {
            self.bounds = Some((f(lo), f(hi)));
        }
        if self.declared_rhs != NO_TYPE {
            self.declared_rhs = f(self.declared_rhs);
        }
    }
}

impl Symbols {
    /// Reads the shared records through the worker's views from here, or no more: a signature, a class's
    /// info, a type parameter's bounds and an alias's record read by the worker outside the
    /// loader's lock with its types in the worker's view, each version translated once
    /// (`arena::RecordView`). Off, the copies go.
    pub fn view_records(&mut self, on: bool) {
        fn view<T: RecordTypes>(on: bool) -> Option<crate::arena::RecordViewFns<T>> {
            on.then_some(crate::arena::RecordViewFns { in_view: T::in_worker_view, in_base: T::in_holder_view, bytes: T::copy_bytes })
        }
        self.syms.set_view(view::<SymInfo>(on));
        self.classes.set_view(view::<ClassInfo>(on));
        self.tparams.set_view(view::<TParamInfo>(on));
        self.aliases.set_view(view::<AliasInfo>(on));
    }

    /// Every record this worker made so far has escaped it (`Arena::escape_own`).
    #[cfg(debug_assertions)]
    pub fn escape_own(&self) {
        self.syms.escape_own();
        self.classes.escape_own();
        self.tparams.escape_own();
        self.aliases.escape_own();
        self.pkgs.escape_own();
        self.overloads.escape_own();
    }

    /// Frees the copies of the versions the views read before their last (`Arena::sweep_view`).
    pub fn sweep_views(&mut self) {
        self.syms.sweep_view();
        self.classes.sweep_view();
        self.tparams.sweep_view();
        self.aliases.sweep_view();
    }

    /// Each type of the records the loader's lock holder is about to publish (`Arena::unpublished`)
    /// with what the record is: the checks' look at a publication before it becomes every
    /// worker's.
    #[cfg(debug_assertions)]
    pub fn each_unpublished_type(&self, f: &mut dyn FnMut(&'static str, TypeId)) {
        fn each<T: RecordTypes>(a: &Arena<T>, f: &mut dyn FnMut(&'static str, TypeId)) {
            for r in a.unpublished() {
                r.each_type(&mut |t| f(T::WHAT, t));
            }
        }
        each(&self.syms, f);
        each(&self.classes, f);
        each(&self.tparams, f);
        each(&self.aliases, f);
    }

    /// Per record kind (signatures, classes, type parameters, aliases), what the views hold and
    /// did.
    pub fn view_counts(&self) -> [crate::arena::ViewCounts; 4] {
        [self.syms.view_counts(), self.classes.view_counts(), self.tparams.view_counts(), self.aliases.view_counts()]
    }
}
impl crate::arena::Record for PkgInfo {}
impl crate::arena::Record for SymId {}
impl crate::arena::Record for PkgId {}
impl crate::arena::Record for Vec<ClassId> {}
impl crate::arena::Record for (SymId, Vec<SymId>) {}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::shared::ReentrantLock;

    #[test]
    fn function_interface_names() {
        use FunctionInterface::*;
        for (name, expected) in [
            ("Function0", Some(Plain(0))),
            ("Function63", Some(Plain(63))),
            ("ContextFunction01", Some(Context(1))),
            ("ImpureFunction2", Some(Impure(2))),
            ("ImpureContextFunction1", Some(ImpureContext(1))),
            ("FunctionXXL", Some(Xxl)),
            ("ContextFunctionXXL", None),
            ("Function", None),
            ("Function١", None),
            ("Function+1", None),
            ("Function2147483648", None),
        ] {
            assert!(FunctionInterface::declared(name) == expected, "{name}");
        }
    }

    /// A build past its signature phase at one worker through the fork, the overlays' shared
    /// namespace: the symbols' tables forked with one class `c`
    /// from before the fork, the store forked with this thread its worker, the views on.
    struct Forked {
        store: Box<TypeStore>,
        syms: Symbols,
        lock: ReentrantLock,
        c: ClassId,
        p: TParamId,
        s: SymId,
        a: AliasId,
    }

    impl Forked {
        fn new() -> Forked {
            let store = Box::new(TypeStore::new());
            store.class(ClassId(1), &[]);
            store.set_exclusive(false);
            let mut syms = Symbols::new();
            let c = syms.new_class(Name(1), ClassKind::Class, 0, Owner::Package(ROOT_PKG), FileId(0), None, Span::default());
            let p = syms.new_tparam(Name(2), 0);
            let s = syms.new_sym(Name(5), SymKind::Def, 0, Owner::Package(ROOT_PKG), FileId(0), None, Span::default());
            let a = AliasId(syms.aliases.push(AliasInfo { upper_through_alias: false, unchecked_override: false, name: Name(6), owner: Owner::Package(ROOT_PKG), file: FileId(0), def: None, tparams: Vec::new(), rhs: ERROR, bounds: None, deprecated: false, js: false, exported: false, declared_rhs: crate::tir::NO_TYPE, completion_noted: false }));
            syms.syms.fork();
            syms.classes.fork();
            syms.tparams.fork();
            syms.aliases.fork();
            assert!(store.fork_overlays(1));
            store.enter_overlay(0);
            syms.view_records(true);
            Forked { store, syms, lock: ReentrantLock::new(), c, p, s, a }
        }

        /// Takes the loader's lock, at depth one what `Worker::lock_taken` does of the tables:
        /// what the hold pushes is staged in the shared region.
        fn take(&mut self) {
            self.lock.lock();
            if crate::shared::lock_depth() == 1 {
                self.syms.sweep_views();
                let s = &mut self.syms;
                s.syms.lock_taken();
                s.classes.lock_taken();
                s.tparams.lock_taken();
                s.aliases.lock_taken();
                for a in [&mut s.syms.alloc_shared, &mut s.classes.alloc_shared, &mut s.tparams.alloc_shared, &mut s.aliases.alloc_shared] {
                    *a = true;
                }
            }
        }

        /// Releases it, at depth one publishing what the hold staged and changed.
        fn release(&mut self) {
            if crate::shared::lock_depth() == 1 {
                let s = &mut self.syms;
                for a in [&mut s.syms.alloc_shared, &mut s.classes.alloc_shared, &mut s.tparams.alloc_shared, &mut s.aliases.alloc_shared] {
                    *a = false;
                }
                s.syms.lock_released();
                s.classes.lock_released();
                s.tparams.lock_released();
                s.aliases.lock_released();
            }
            self.lock.unlock();
        }

        /// A class type of `k` in this thread's namespace: the worker's overlay outside the
        /// lock, the base under it.
        fn ty(&self, k: u32) -> TypeId {
            self.store.class(ClassId(k), &[])
        }
    }

    impl Drop for Forked {
        fn drop(&mut self) {
            // A test that panics under the lock leaves it held: the lock goes unheld.
            while crate::shared::lock_depth() > 0 {
                self.lock.unlock();
            }
            self.syms.view_records(false);
            self.store.leave_overlay();
        }
    }

    /// The state's one word: the three states without a name, and every name above them.
    #[test]
    fn a_dispatch_state_is_a_name_or_one_of_three_without() {
        for d in [Dispatch::UNKNOWN, Dispatch::IN_PROGRESS, Dispatch::PLAIN] {
            assert_eq!(d.name(), None);
            assert!(!d.is_named());
        }
        // Every name, the first ones and the last the word can hold, is its own state and none of the three.
        for n in [0, 1, 2, 3, 70_000, u32::MAX - 3] {
            let d = Dispatch::named(Name(n));
            assert_eq!(d.name(), Some(Name(n)));
            assert!(d.is_named());
            assert!(d != Dispatch::UNKNOWN && d != Dispatch::IN_PROGRESS && d != Dispatch::PLAIN);
        }
        assert_eq!(std::mem::size_of::<Dispatch>(), 4);
    }

    /// The worker made `C9` before the holder made the base's: a record the holder publishes
    /// with the base's reads as the worker's own for the worker and as the base's for the holder,
    /// and the metadata-only read takes it as it is.
    #[test]
    fn a_worker_reads_its_own_equivalent_and_the_holder_the_bases() {
        let mut f = Forked::new();
        let own = f.ty(9);
        f.take();
        let base = f.ty(9);
        assert_ne!(own, base, "the holder's view is the base alone");
        f.syms.class_mut(f.c).parents = vec![base];
        f.release();
        assert_eq!(f.syms.class(f.c).parents, vec![own]);
        assert_eq!(f.syms.class_raw(f.c).parents, vec![base]);
        f.take();
        assert_eq!(f.syms.class(f.c).parents, vec![base]);
        f.release();
    }

    /// A base type the worker holds no equivalent of is its canonical one: read as it is, the
    /// record not copied.
    #[test]
    fn a_record_whose_types_are_canonical_is_read_as_it_is() {
        let mut f = Forked::new();
        f.take();
        let base = f.ty(9);
        f.syms.class_mut(f.c).parents = vec![base];
        f.release();
        let read: *const ClassInfo = &*f.syms.class(f.c);
        assert_eq!(f.syms.class(f.c).parents, vec![base]);
        assert!(std::ptr::eq(read, f.syms.class_raw(f.c)), "a copy of a record nothing moves in");
        assert_eq!(f.syms.classes.view_counts().copies, 0);
    }

    /// An unshared path reads as the worker's one representative of its origin.
    #[test]
    fn an_unshared_path_reads_as_the_workers_representative() {
        let mut f = Forked::new();
        let own = f.store.term_unshared(SymId(3));
        let p = f.p;
        f.take();
        let exported = f.store.export(own);
        assert_ne!(exported, own);
        f.syms.tparams.get_mut(p.0).upper = exported;
        f.release();
        assert_eq!(f.syms.tparam(p).upper, own);
    }

    /// Within one hold the holder reads its working copy as it changes (a read, a change, a read),
    /// never a view's cache; the worker's read after the release is the new version's.
    #[test]
    fn a_read_within_the_hold_sees_the_change() {
        let mut f = Forked::new();
        let own = f.ty(9);
        assert!(f.syms.class(f.c).parents.is_empty());
        f.take();
        assert!(f.syms.class(f.c).parents.is_empty());
        let base = f.ty(9);
        f.syms.class_mut(f.c).parents = vec![base];
        assert_eq!(f.syms.class(f.c).parents, vec![base]);
        let this = f.ty(10);
        f.syms.class_mut(f.c).this_type = Some(this);
        assert_eq!(f.syms.class(f.c).this_type, Some(this));
        f.release();
        assert_eq!(f.syms.class(f.c).parents, vec![own]);
        assert_eq!(f.syms.class(f.c).this_type, Some(this));
    }

    /// A completion that completes another within it (the lock taken again, a record staged)
    /// reads the outer record half made, its parents in place and its self type not yet, as
    /// `complete_class_def` leaves it; after the outermost release the worker reads both whole.
    #[test]
    fn a_recursive_completion_reads_the_record_half_made() {
        let mut f = Forked::new();
        let own = f.ty(9);
        f.take();
        let base = f.ty(9);
        f.syms.class_mut(f.c).parents = vec![base];
        f.take();
        let d = f.syms.new_class(Name(4), ClassKind::Class, 0, Owner::Package(ROOT_PKG), FileId(0), None, Span::default());
        assert!(d.0 < crate::arena::LOCAL_BASE, "a record the hold pushes is the shared region's");
        assert_eq!(f.syms.class(f.c).parents, vec![base]);
        assert_eq!(f.syms.class(f.c).this_type, None);
        f.syms.class_mut(d).parents = vec![base];
        f.release();
        f.syms.class_mut(f.c).this_type = Some(base);
        f.release();
        assert_eq!(f.syms.class(f.c).parents, vec![own]);
        assert_eq!(f.syms.class(f.c).this_type, Some(own));
        assert_eq!(f.syms.class(d).parents, vec![own]);
    }

    /// Each publication is a version of its own: the worker reads the latest, translated once
    /// per version and not at every read, the copies of the versions before freed once no read
    /// can hold them.
    #[test]
    fn reads_follow_successive_publications_and_translate_each_once() {
        let mut f = Forked::new();
        let own = [f.ty(9), f.ty(10)];
        let mut base = Vec::new();
        for (k, &own) in own.iter().enumerate() {
            f.take();
            base.push(f.ty(9 + k as u32));
            f.syms.class_mut(f.c).parents = base.clone();
            f.release();
            assert_eq!(f.syms.class(f.c).parents[k], own);
            assert_eq!(f.syms.class(f.c).parents[k], own);
        }
        let counts = f.syms.classes.view_counts();
        assert_eq!((counts.records, counts.copies, counts.retired, counts.translated), (1, 1, 1, 2));
        f.take();
        f.release();
        assert_eq!(f.syms.classes.view_counts().retired, 0);
    }

    /// A signature, an alias's record and a constructor's parameters are read in the view as a
    /// class's parents are.
    #[test]
    fn signatures_aliases_and_constructors_read_in_the_view() {
        let mut f = Forked::new();
        let own = f.ty(9);
        let (s, a) = (f.s, f.a);
        f.take();
        let base = f.ty(9);
        f.syms.sym_mut(s).sig = Some(Arc::new(MethodSig::value(base)));
        let alias = f.syms.aliases.get_mut(a.0);
        alias.rhs = base;
        alias.bounds = Some((NOTHING, base));
        let param = ParamSig { name: Name(7), ty: base, by_name: false, repeated: false, has_default: false, sym: s };
        f.syms.class_mut(f.c).ctor = vec![ClauseSig { params: vec![param], is_using: false, is_implicit: false }];
        f.release();
        assert_eq!(f.syms.sym(s).sig.as_ref().unwrap().ret, own);
        assert_eq!(f.syms.sig(s).ret, own);
        assert_eq!((f.syms.alias(a).rhs, f.syms.alias(a).bounds), (own, Some((NOTHING, own))));
        assert_eq!(f.syms.class(f.c).ctor[0].params[0].ty, own);
    }

    /// The version the fork left of a shared record is read as it is, its types every worker's,
    /// with no translation and nothing kept.
    #[test]
    fn the_version_the_fork_left_is_read_as_it_is() {
        let f = Forked::new();
        let read: *const ClassInfo = &*f.syms.class(f.c);
        assert!(std::ptr::eq(read, f.syms.class_raw(f.c)));
        assert_eq!(f.syms.classes.view_counts().translated, 0);
        assert_eq!(f.syms.classes.view_counts().records, 0);
    }

    /// A worker's own record is its own: read as it is, whatever its types.
    #[test]
    fn a_workers_own_record_is_not_viewed() {
        let mut f = Forked::new();
        let own = f.ty(9);
        let d = f.syms.new_class(Name(4), ClassKind::Anon, 0, Owner::Local, FileId(0), None, Span::default());
        assert!(d.0 >= crate::arena::LOCAL_BASE);
        f.syms.class_mut(d).parents = vec![own];
        assert_eq!(f.syms.class(d).parents, vec![own]);
        assert_eq!(f.syms.classes.view_counts().translated, 0);
    }

    /// Two workers over one fork,
    /// each on a thread of its own: worker 1, on a thread it leaves before worker 0 reads, makes a
    /// type parameter bounded by a type of its overlay and, when `escape`, lets it escape (what the
    /// release of its hold of the loader's lock does, `escape_own`); worker 0, this thread, reads
    /// the record by its id with the views on.
    #[cfg(debug_assertions)]
    struct Peers {
        store: Box<TypeStore>,
        syms: Symbols,
        peer: Symbols,
        lock: ReentrantLock,
        p: TParamId,
        bound: TypeId,
    }

    #[cfg(debug_assertions)]
    impl Peers {
        fn new(escape: bool) -> Peers {
            let store = Box::new(TypeStore::new());
            store.class(ClassId(1), &[]);
            store.set_exclusive(false);
            let mut syms = Symbols::new();
            syms.syms.fork();
            syms.classes.fork();
            syms.tparams.fork();
            syms.aliases.fork();
            syms.pkgs.fork();
            syms.overloads.fork();
            assert!(store.fork_overlays(2));
            let mut peer = syms.attach(1);
            let (p, bound) = std::thread::scope(|s| {
                let (store, peer) = (&*store, &mut peer);
                s.spawn(move || {
                    store.enter_overlay(1);
                    let bound = store.class(ClassId(9), &[]);
                    let p = peer.new_tparam(Name(3), 0);
                    peer.tparams[p.idx()].upper = bound;
                    if escape {
                        peer.escape_own();
                    }
                    store.leave_overlay();
                    (p, bound)
                })
                .join()
                .unwrap()
            });
            store.enter_overlay(0);
            syms.view_records(true);
            Peers { store, syms, peer, lock: ReentrantLock::new(), p, bound }
        }
    }

    #[cfg(debug_assertions)]
    impl Drop for Peers {
        fn drop(&mut self) {
            while crate::shared::lock_depth() > 0 {
                self.lock.unlock();
            }
            self.syms.view_records(false);
            self.store.leave_overlay();
        }
    }

    #[cfg(debug_assertions)]
    fn panic_text(r: std::thread::Result<impl Sized>) -> String {
        match r {
            Ok(_) => String::new(),
            Err(e) => e.downcast_ref::<String>().cloned().or_else(|| e.downcast_ref::<&str>().map(|s| s.to_string())).unwrap_or_default(),
        }
    }

    /// The enforcement at two threads, the refusal: a peer's record read raw hands worker 0 a
    /// type of worker 1's overlay, which its first read through the store refuses.
    #[cfg(debug_assertions)]
    #[test]
    fn a_peers_record_read_raw_is_refused() {
        let f = Peers::new(true);
        let raw = f.syms.tparams.raw(f.p.0).upper;
        assert_eq!(raw, f.bound);
        let refused = panic_text(std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| f.store.get(raw))));
        assert!(refused.contains("from a peer's overlay"), "the peer's type read raw was not refused: {:?}", refused);
    }

    /// The enforcement at two threads, the acceptance: the same record read through worker 0's
    /// view hands over its bound imported, worker 0's own type of that structure, which the store
    /// reads without a refusal; the record is translated at its first read and kept by its id.
    #[cfg(debug_assertions)]
    #[test]
    fn a_peers_record_read_through_the_view_is_imported() {
        let f = Peers::new(true);
        let upper = f.syms.tparam(f.p).upper;
        assert_ne!(upper, f.bound);
        assert_eq!(crate::arena::worker_of(upper.0), Some(0));
        assert!(matches!(f.store.get(upper), crate::types::Type::Class(ClassId(9), _)));
        assert_eq!(f.syms.tparam(f.p).upper, upper);
        let counts = f.syms.tparams.view_counts();
        assert_eq!((counts.peer_reads, counts.peer_translated, counts.peer_copies), (2, 1, 1));
    }

    /// The loader's lock holder reads a peer's record through its view too, the base's: the
    /// bound exported.
    #[cfg(debug_assertions)]
    #[test]
    fn a_peers_record_read_by_the_holder_is_exported() {
        let mut f = Peers::new(true);
        f.lock.lock();
        f.syms.tparams.lock_taken();
        let upper = f.syms.tparam(f.p).upper;
        assert!(upper.0 < crate::arena::LOCAL_BASE, "the holder's read of a peer's bound is the base's");
        assert!(matches!(f.store.get(upper), crate::types::Type::Class(ClassId(9), _)));
        f.syms.tparams.lock_released();
        f.lock.unlock();
    }

    /// A peer reads a record only once it has escaped its owner: an id that reaches the reader
    /// without the release that publishes it is refused.
    #[cfg(debug_assertions)]
    #[test]
    fn a_peers_record_read_before_it_escaped_is_refused() {
        let f = Peers::new(false);
        let refused = panic_text(std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| f.syms.tparam(f.p).upper)));
        assert!(refused.contains("before it escaped"), "the unpublished record's read was not refused: {:?}", refused);
    }

    /// Once a peer has read a record, its owner never writes it: the peers' views keep what they
    /// read by the id.
    #[cfg(debug_assertions)]
    #[test]
    fn an_owners_write_after_a_peers_read_is_refused() {
        let mut f = Peers::new(true);
        let _ = f.syms.tparam(f.p).upper;
        let p = f.p;
        let refused = panic_text(std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| f.peer.tparams[p.idx()].upper = crate::tir::NO_TYPE)));
        assert!(refused.contains("after a peer read it"), "the owner's write after a peer's read was not refused: {:?}", refused);
    }

    /// Every mutable accessor of an owner's records refuses a record a peer has read, not the
    /// indexed write alone: a write through `iter_mut`, `rfind_mut` or `last_mut` would change
    /// the record under the peer's translation of it.
    #[cfg(debug_assertions)]
    #[test]
    fn an_owners_write_through_its_mutable_accessors_after_a_peers_read_is_refused() {
        let mut f = Peers::new(true);
        let _ = f.syms.tparam(f.p).upper;
        for (how, write) in [
            ("iter_mut", (|p: &mut Symbols| p.tparams.iter_mut().for_each(|t| t.upper = crate::tir::NO_TYPE)) as fn(&mut Symbols)),
            ("rfind_mut", |p: &mut Symbols| p.tparams.rfind_mut(|_| true).into_iter().for_each(|t| t.upper = crate::tir::NO_TYPE)),
            ("last_mut", |p: &mut Symbols| p.tparams.last_mut().into_iter().for_each(|t| t.upper = crate::tir::NO_TYPE)),
        ] {
            let refused = panic_text(std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| write(&mut f.peer))));
            assert!(refused.contains("after a peer read it"), "the owner's write through {} after a peer's read was not refused: {:?}", how, refused);
        }
        assert_eq!(f.peer.tparams[f.p.idx()].upper, f.bound);
    }

    /// The release's check refuses a record the holder is about to publish with a type of the
    /// worker's overlay, which a site forgot to export.
    #[cfg(debug_assertions)]
    #[test]
    #[should_panic(expected = "published into a class's info")]
    fn an_unexported_type_in_a_publication_is_refused() {
        let mut f = Forked::new();
        let own = f.ty(9);
        f.take();
        f.syms.class_mut(f.c).parents = vec![own];
        let store: &TypeStore = &f.store;
        f.syms.each_unpublished_type(&mut |what, t| crate::types::view::published(store, what, t));
    }

    /// A class's order of its type-level declarations holds the values of its two maps, each
    /// once, in the order their names were first entered: a name entered again keeps its place.
    #[test]
    fn a_type_level_declaration_entered_again_keeps_its_place() {
        let mut syms = Symbols::new();
        let c = syms.new_class(Name(1), ClassKind::Class, 0, Owner::Package(ROOT_PKG), FileId(0), None, Span::default());
        let mut info = syms.class_mut(c);
        for (name, k) in [(Name(2), ClassId(7)), (Name(3), ClassId(8))] {
            let old = info.nested.insert(name, k);
            info.order_nested(old, k);
        }
        let old = info.type_aliases.insert(Name(4), AliasId(5));
        info.order_alias(old, AliasId(5));
        assert!(info.type_order_holds());
        let old = info.nested.insert(Name(2), ClassId(9));
        info.order_nested(old, ClassId(9));
        assert_eq!(info.type_order, vec![TypeDecl::Class(ClassId(9)), TypeDecl::Class(ClassId(8)), TypeDecl::Alias(AliasId(5))]);
        assert!(info.type_order_holds());
        info.type_order.pop();
        assert!(!info.type_order_holds());
    }
}

/// A name's bit in `ClassInfo::names_mask`.
#[inline]
pub const fn name_bit(n: Name) -> u64 {
    1 << (n.0.wrapping_mul(0x9E37_79B9) >> 26)
}

impl ClassInfo {
    /// Whether the class's table or extensions may have the name: false only where neither has.
    #[inline]
    pub fn may_have(&self, n: Name) -> bool {
        self.names_mask & name_bit(n) != 0
    }
}

/// A type-level declaration of a class: a nested class or a type alias (`ClassInfo::type_order`).
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum TypeDecl {
    Class(ClassId),
    Alias(AliasId),
}

impl ClassInfo {
    /// Records `k`, just entered in `nested` under a name that held `old`: in `old`'s place where
    /// there was one, else last.
    pub fn order_nested(&mut self, old: Option<ClassId>, k: ClassId) {
        self.order_type(old.map(TypeDecl::Class), TypeDecl::Class(k));
    }

    /// Records `a`, just entered in `type_aliases` under a name that held `old`: in `old`'s place
    /// where there was one, else last.
    pub fn order_alias(&mut self, old: Option<AliasId>, a: AliasId) {
        self.order_type(old.map(TypeDecl::Alias), TypeDecl::Alias(a));
    }

    /// Whether `type_order` holds the values of `nested` and `type_aliases`, each once.
    pub fn type_order_holds(&self) -> bool {
        self.type_order.len() == self.nested.len() + self.type_aliases.len()
            && self.type_order.iter().all(|e| match e {
                TypeDecl::Class(k) => self.nested.values().any(|v| v == k),
                TypeDecl::Alias(a) => self.type_aliases.values().any(|v| v == a),
            })
    }

    fn order_type(&mut self, old: Option<TypeDecl>, new: TypeDecl) {
        if let Some(at) = old.and_then(|o| self.type_order.iter().position(|&e| e == o)) {
            self.type_order[at] = new;
        } else if !self.type_order.contains(&new) {
            self.type_order.push(new);
        }
    }
}
