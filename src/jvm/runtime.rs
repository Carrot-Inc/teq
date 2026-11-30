//! The part of the JVM runtime that the subset cannot express: the launcher's name and the
//! function interfaces past scala-library's `Function22`. Everything else is `std/jvm.scala`,
//! compiled with the program, or scala-library's own classes.

use super::names::*;
use super::plan::{method_def, write_declarations};
use crate::intern::{Interner, Name};
use crate::lir::{ClassDef, ClassFlags, MethodFlags};
use crate::types::*;
use std::collections::BTreeMap;
use std::rc::Rc;
use std::sync::Arc;

pub const LAUNCHER: &str = "TeqMain";

/// Methods named by generated code, bound at declaration entry like dotty's
/// `BoxesRunTimeModule_externalEquals` (Definitions.scala 518–519, BCodeBodyBuilder.scala 1703–1715).
#[derive(Clone, Copy)]
pub enum Helper {
    Equal,
    AnyHash,
    Mix,
    FinalizeHash,
    SeqPattern,
    InterpolateS,
    InterpolateRaw,
    ArrayApply,
    ArrayUpdate,
    ArrayLength,
    ArrayClone,
    IsArray,
}

impl Helper {
    pub fn name(self) -> &'static str {
        match self {
            Self::ArrayApply => "array_apply",
            Self::ArrayUpdate => "array_update",
            Self::ArrayLength => "array_length",
            Self::ArrayClone => "array_clone",
            Self::IsArray => "isArray",
            Self::Equal => "equal",
            Self::AnyHash => "anyHash",
            Self::Mix => "mix",
            Self::FinalizeHash => "finalizeHash",
            Self::SeqPattern => "seqPattern",
            Self::InterpolateS => "interpolateS",
            Self::InterpolateRaw => "interpolateRaw",
        }
    }

    pub fn array_op(token: &str) -> Option<Self> {
        [Self::ArrayApply, Self::ArrayUpdate, Self::ArrayLength, Self::ArrayClone]
            .into_iter().find(|role| role.name() == token)
    }

    pub fn declared(input: &str, name: &str) -> Option<Self> {
        use Helper::*;
        let roles: &[Helper] = match input {
            RUNTIME_SOURCE => &[Equal, AnyHash, Mix, FinalizeHash, SeqPattern, ArrayApply, ArrayUpdate, ArrayLength, ArrayClone, IsArray],
            "<std>/jvm_scala_library.scala" => &[InterpolateS, InterpolateRaw],
            _ => return None,
        };
        roles.iter().copied().find(|role| role.name() == name)
    }
}

#[derive(Clone, Copy)]
pub enum RuntimeClass {
    PartialFunctionImpl,
    Throwable,
    JavaScriptException,
    MatchError,
    ArithmeticException,
    NullPointerException,
    NumberFormatException,
    IndexOutOfBoundsException,
    StringIndexOutOfBoundsException,
    ArrayIndexOutOfBoundsException,
    IllegalArgumentException,
    NoSuchElementException,
    RuntimeException,
    UnsupportedOperationException,
    AssertionError,
    NotImplementedError,
    ClassCastException,
    PatternSyntaxException,
    NegativeArraySizeException,
    ClassNotFoundException,
}

impl RuntimeClass {
    /// The classes implicit throws can reach, in root visitation order. Dotty binds each
    /// qualified exception once (Definitions.scala 681–715, 773).
    pub const THROWN: &'static [(Self, &'static str, &'static str)] = &[
        (Self::Throwable, "java.lang", "Throwable"),
        (Self::JavaScriptException, "js", "JavaScriptException"),
        (Self::MatchError, "scala", "MatchError"),
        (Self::ArithmeticException, "java.lang", "ArithmeticException"),
        (Self::NullPointerException, "java.lang", "NullPointerException"),
        (Self::NumberFormatException, "java.lang", "NumberFormatException"),
        (Self::IndexOutOfBoundsException, "java.lang", "IndexOutOfBoundsException"),
        (Self::StringIndexOutOfBoundsException, "java.lang", "StringIndexOutOfBoundsException"),
        (Self::ArrayIndexOutOfBoundsException, "java.lang", "ArrayIndexOutOfBoundsException"),
        (Self::IllegalArgumentException, "java.lang", "IllegalArgumentException"),
        (Self::NoSuchElementException, "java.util", "NoSuchElementException"),
        (Self::RuntimeException, "java.lang", "RuntimeException"),
        (Self::UnsupportedOperationException, "java.lang", "UnsupportedOperationException"),
        (Self::AssertionError, "java.lang", "AssertionError"),
        (Self::NotImplementedError, "scala", "NotImplementedError"),
        (Self::ClassCastException, "java.lang", "ClassCastException"),
    ];

    pub const TEMPLATE_FAILURES: &'static [(Self, &'static str, &'static str)] = &[
        (Self::PatternSyntaxException, "java.util.regex", "PatternSyntaxException"),
        (Self::NegativeArraySizeException, "java.lang", "NegativeArraySizeException"),
        (Self::ClassNotFoundException, "java.lang", "ClassNotFoundException"),
    ];

    pub fn exception(name: &str) -> Option<(Self, &'static str)> {
        Self::THROWN.iter().chain(Self::TEMPLATE_FAILURES)
            .find(|&&(_, _, n)| n == name).map(|&(role, pkg, _)| (role, pkg))
    }

    pub fn declared(input: &str, name: &str) -> Option<Self> {
        match (input, name) {
            (RUNTIME_SOURCE, "PartialFunctionImpl") => Some(Self::PartialFunctionImpl),
            ("<std>/js.scala", "JavaScriptException") => Some(Self::JavaScriptException),
            _ => None,
        }
    }
}

pub const RUNTIME_SOURCE: &str = "<std>/jvm.scala";

/// The source declarations of a binary owner in template text. Java static members belong
/// to the module linked to the class (Definitions.scala 519–525, 643–645).
#[derive(Clone, Copy, PartialEq, Eq, Hash)]
pub enum TemplateOwner {
    Class(ClassId),
    Platform { class: Option<ClassId>, statics: Option<ClassId> },
    FileModule(ClassId),
}

#[derive(Clone, Default, PartialEq, Eq, Hash)]
struct Bindings {
    roles: [Option<SymId>; Helper::IsArray as usize + 1],
    classes: [Option<ClassId>; RuntimeClass::ClassNotFoundException as usize + 1],
    /// Top-level terms of the file whose module a template's `rt` instruction loads.
    terms: BTreeMap<Name, SymId>,
}

#[derive(Clone, Default, PartialEq, Eq, Hash)]
pub struct Helpers(Option<Arc<Bindings>>);

impl Helpers {
    pub fn bind(&mut self, input: &str, role: Option<Helper>, name: Name, sym: SymId) {
        let bindings = Arc::make_mut(self.0.get_or_insert_with(Arc::default));
        if input == RUNTIME_SOURCE {
            bindings.terms.insert(name, sym);
        }
        if let Some(role) = role {
            bindings.roles[role as usize] = Some(sym);
        }
    }

    pub fn bind_class(&mut self, role: RuntimeClass, class: ClassId) {
        Arc::make_mut(self.0.get_or_insert_with(Arc::default)).classes[role as usize] = Some(class);
    }

    pub fn class(&self, role: RuntimeClass) -> Option<ClassId> {
        self.0.as_ref()?.classes[role as usize]
    }

    pub fn is_runtime_exception(&self, class: ClassId) -> bool {
        RuntimeClass::THROWN.iter().chain(RuntimeClass::TEMPLATE_FAILURES)
            .any(|&(role, _, _)| self.class(role) == Some(class))
    }

    pub fn binds_class(&self, class: ClassId) -> bool {
        [RuntimeClass::PartialFunctionImpl, RuntimeClass::JavaScriptException]
            .into_iter().any(|role| self.class(role) == Some(class))
    }

    pub fn runtime_term(&self, interner: &Interner, name: &str) -> Option<SymId> {
        self.0.as_ref()?.terms.get(&interner.lookup(name)?).copied()
    }

    pub fn get(&self, role: Helper) -> Option<SymId> {
        self.0.as_ref()?.roles[role as usize]
    }
}

/// Declaration bindings consumed by the reach walk. Class emission depends on what the walk reaches.
#[derive(Clone, Default)]
pub struct TemplateOwners(Option<Arc<BTreeMap<String, TemplateOwner>>>);

impl TemplateOwners {
    pub fn binds_platform_class(&self, class: ClassId) -> bool {
        self.0.as_ref().is_some_and(|owners| owners.values().any(|owner| matches!(owner,
            TemplateOwner::Platform { class: a, statics: s } if *a == Some(class) || *s == Some(class))))
    }

    pub fn bind_template_class(&mut self, name: String, class: ClassId) {
        let owners = Arc::make_mut(self.0.get_or_insert_with(Arc::default));
        if matches!(owners.get(&name), None | Some(TemplateOwner::Class(_))) {
            owners.insert(name, TemplateOwner::Class(class));
        }
    }

    pub fn bind_platform_owner(&mut self, name: &str, id: ClassId, module: bool) {
        let owners = Arc::make_mut(self.0.get_or_insert_with(Arc::default));
        let (mut class, mut statics) = match owners.get(name) {
            Some(&TemplateOwner::Platform { class, statics }) => (class, statics),
            _ => (None, None),
        };
        if module { statics = Some(id) } else { class = Some(id) }
        owners.insert(name.to_owned(), TemplateOwner::Platform { class, statics });
    }

    pub fn bind_file_module(&mut self, name: String, class: ClassId) {
        Arc::make_mut(self.0.get_or_insert_with(Arc::default)).insert(name, TemplateOwner::FileModule(class));
    }

    pub fn template_owner(&self, name: &str) -> Option<TemplateOwner> {
        self.0.as_ref()?.get(name).copied()
    }
}

/// The classes scalac erases `Nothing` and `Null` to, which scala-library holds: the component
/// of their arrays, and their type in a descriptor.
pub const ARRAY_MARKERS: [&str; 2] = ["scala/runtime/Nothing$", "scala/runtime/Null$"];

/// `scala.FunctionN` for an arity scala-library has no interface for (above 22): lambdas of
/// that many parameters need one all the same.
pub fn function_interface(arity: usize, output_version: u32) -> (String, Vec<u8>) {
    let name = format!("scala/Function{}", arity);
    let desc = format!("({})Ljava/lang/Object;", "Ljava/lang/Object;".repeat(arity));
    let class = ClassDef {
        name: Rc::from(name.as_str()),
        flags: ClassFlags { interface: true, is_abstract: true, ..ClassFlags::default() },
        superclass: Rc::from(OBJECT),
        methods: vec![method_def(MethodFlags::ABSTRACT, "apply", &desc)],
        ..ClassDef::default()
    };
    (name, write_declarations(&class, output_version))
}

#[cfg(test)]
mod tests {
    use super::RUNTIME_SOURCE;
    use crate::{ast::Asts, frontend::parse_one, intern::Interner, names, parser::Syntax, source::{Diagnostics, FileId, Sources}};

    #[test]
    fn runtime_calls_resolve_in_the_runtime_file() {
        let mut opts = crate::parse_file_options("check", &["Main.scala".into()]);
        opts.std = crate::StdMode::ScalaLibrary;
        opts.jvm = true;
        let mut interner = Interner::new();
        let mut diagnostics = Diagnostics::default();
        let (files, asts, blocks, std, selected, unlocked) =
            crate::parse_build(&opts, None, Vec::new(), &mut interner, &mut diagnostics);
        assert!(!diagnostics.has_errors());
        let runtime = FileId(std.iter().position(|s| s.index.path == RUNTIME_SOURCE).unwrap() as u32);
        let files = Sources::new(files);
        let asts = Asts::new(asts);
        let mut typer = crate::typer::Typer::new(&asts, &files, &interner);
        typer.set_jvm();
        crate::install_std(&mut typer, std, &selected, &blocks, unlocked);
        typer.enter_all();
        for &id in &asts[runtime.0 as usize].top_level {
            let sym = typer.def_syms.get(runtime.0 as usize, &id).copied().or_else(|| {
                let class = *typer.def_classes.get(runtime.0 as usize, &id)?;
                typer.syms.class(class).module_sym
            });
            if let Some(sym) = sym {
                let name = interner.get(typer.syms.sym(sym).name);
                assert_eq!(typer.std.jvm_helpers.runtime_term(&interner, name), Some(sym), "{name}");
            }
        }
        for slot in &typer.std.slots {
            let path = slot.index.path;
            let (asts, diagnostics) = parse_one(slot.text, &interner, Syntax { std: true, ..Syntax::default() });
            assert!(diagnostics.errors.is_empty(), "{path}: {:?}", diagnostics.errors);
            for ast in asts {
                for def in &ast.defs {
                    let annotation = def.annots.iter().find(|a| a.name == names::JVM_LINK)
                        .or_else(|| def.annots.iter().find(|a| a.name == names::JVM));
                    let Some(text) = annotation.and_then(|a| ast.annot_args(a).first()) else { continue };
                    let tokens = super::super::intrinsic::tokenize(ast.str(*text));
                    for (i, op) in tokens.iter().enumerate() {
                        if op == "rtcall" {
                            let (name, _) = tokens[i + 1].split_once('(').expect("rtcall descriptor");
                            let sym = typer.std.jvm_helpers.runtime_term(&interner, name)
                                .unwrap_or_else(|| panic!("{path}: missing rtcall {name}"));
                            assert_eq!(typer.syms.sym(sym).file, runtime, "{path}: {name}");
                        }
                    }
                }
            }
        }
    }
}
