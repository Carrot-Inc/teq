//! The part of the JVM runtime that the subset cannot express: the launcher's name and the
//! function interfaces past scala-library's `Function22`. Everything else is `std/jvm.scala`,
//! compiled with the program, or scala-library's own classes.

use super::names::*;
use super::plan::{method_def, write_declarations};
use crate::lir::{ClassDef, ClassFlags, MethodFlags};
use crate::types::*;
use std::rc::Rc;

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
}

impl Helper {
    pub fn name(self) -> &'static str {
        match self {
            Self::Equal => "equal",
            Self::AnyHash => "anyHash",
            Self::Mix => "mix",
            Self::FinalizeHash => "finalizeHash",
            Self::SeqPattern => "seqPattern",
            Self::InterpolateS => "interpolateS",
            Self::InterpolateRaw => "interpolateRaw",
        }
    }

    pub fn declared(input: &str, name: &str) -> Option<Self> {
        use Helper::*;
        let roles: &[Helper] = match input {
            "<std>/jvm.scala" => &[Equal, AnyHash, Mix, FinalizeHash, SeqPattern],
            "<std>/jvm_scala_library.scala" => &[InterpolateS, InterpolateRaw],
            _ => return None,
        };
        roles.iter().copied().find(|role| role.name() == name)
    }
}

#[derive(Clone, Copy, Default, PartialEq, Eq, Hash)]
pub struct Helpers([Option<SymId>; 7]);

impl Helpers {
    pub fn bind(&mut self, role: Helper, sym: SymId) {
        self.0[role as usize] = Some(sym);
    }

    pub fn get(&self, role: Helper) -> Option<SymId> {
        self.0[role as usize]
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

