use super::*;
use crate::arena::LOCAL_BASE;
use crate::ast::{Ast, Asts, ListRef};
use crate::intern::Interner;
use crate::source::{DiagOwner, FileId, SourceFile, Sources};
use crate::symbols::MethodSig;
use crate::tir::{AccessorNote, TExpr};
use crate::typer::apply::{ForMapMark, MethodCall};
use crate::typer::inlining::Kept;
use crate::typer::state::PendingCall;
use crate::typer::TVarInfo;
use crate::types::ANY;

fn refused(field: &str, plant: impl FnOnce(&mut Worker)) {
    let asts = Asts::new(vec![Ast::new(0)]);
    let files = Sources::new(vec![SourceFile { path: "A.scala".into(), text: String::new(), is_std: false, key: "A.scala".into() }]);
    let interner = Interner::new();
    let mut w = Worker::new(&asts, &files, &interner);
    plant(&mut w);
    let err = w.check_merge(w.types.len().0 as u32).unwrap_err();
    assert!(err.contains(&format!("in {field}; first:")), "{err}");
}

#[test]
fn refuses_tvar_origin() {
    refused("TVarExtra::origin", |w| {
        let mut info = TVarInfo::default();
        info.set_origin(TParamId(LOCAL_BASE));
        w.tvars.push(info);
    });
}

#[test]
fn refuses_checked_classes() {
    refused("Inlining::checked_classes", |w| w.inlining.checked_classes.push(true));
}

#[test]
fn refuses_accessor_shape() {
    for expr in [TExpr::Static(SymId(LOCAL_BASE)), TExpr::New(ClassId(LOCAL_BASE), ListRef::EMPTY)] {
        refused("AccessorNote::shape", |w| {
            let node = w.prog.add(TExpr::Unit);
            let note = AccessorNote { file: FileId(0), span: Default::default(), msg: "".into(), shape: expr.reference_shape() };
            w.prog.forward.accessors.insert(node, note);
        });
    }
}

#[test]
fn refuses_last_env() {
    refused("Inlining::last_env", |w| w.inlining.last_env = Some(w.env.clone().into()));
}

#[test]
fn refuses_class_bodies() {
    refused("Program::class_bodies", |w| w.prog.class_bodies.insert(ClassId(0), 0));
}

#[test]
fn refuses_pending_for_map() {
    refused("PendingCall::for_map", |w| {
        let node = w.prog.add(TExpr::Unit);
        let at = w.walk_place();
        let call = PendingCall {
            call: MethodCall { recv: None, sym: SymId(0), owner_subst: Vec::new(), ext_recv: None, prefix: None, refined: None },
            sig: MethodSig::value(ANY).into(),
            subst: Vec::new(),
            args: Vec::new(),
            arg_types: Vec::new(),
            ret_ty: ANY,
            span: Default::default(),
            expected: None,
            env: w.env.clone().into(),
            gadt: Vec::new(),
            body_node: None,
            of_bodies: false,
            owner: DiagOwner::NONE,
            completing: Vec::new(),
            owners: Vec::new(),
            tree_owner: None,
            bodies_in_progress: Vec::new(),
            at_end: false,
            for_map: Some(ForMapMark { recv: node, recv_ty: ANY, watch: Default::default() }.into()),
            outer_locals: Vec::new(),
            recv_type: None,
            recv_this_written: None,
        };
        w.inlining.kept.push(Kept { node, typed_as: ANY, call: Some(call), held: Vec::new(), at });
    });
}
