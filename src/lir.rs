//! The lowered IR of the class-based targets: a method body after the platform lowering
//! (erasure, boxing, the choice of each member's reference), as a tree of nodes that leave
//! values of erased types, and the erased names it speaks in: types, and the references to
//! classes and members that stand where an erased symbol table would. The JVM back end writes
//! bytecode from it (docs/LIR.md).

use crate::source::FileId;
use crate::tir::TExprId;
use crate::types::{ClassId, SymId};
use std::hash::{Hash, Hasher};
use std::rc::Rc;

/// An erased type: a primitive, or a class or interface by its binary name with `/` between
/// the packages (an array is its element's descriptor behind `[`). `V` is no value: the result
/// of a method that returns `Unit`. The named variants share the same descriptor and compare by name
/// (docs/LIR.md, "The vocabulary").
#[derive(Clone, Debug)]
pub enum ErasedType {
    V,
    Z,
    B,
    S,
    C,
    I,
    J,
    F,
    D,
    L(Rc<str>),
    /// The underlying value of a value class whose box could also have this erased type.
    Underlying(Rc<str>),
}

impl ErasedType {
    pub fn name(&self) -> Option<&Rc<str>> {
        match self {
            Self::L(n) | Self::Underlying(n) => Some(n),
            _ => None,
        }
    }
}

impl PartialEq for ErasedType {
    fn eq(&self, other: &Self) -> bool {
        match (self.name(), other.name()) {
            (Some(a), Some(b)) => a == b,
            _ => std::mem::discriminant(self) == std::mem::discriminant(other),
        }
    }
}

impl Eq for ErasedType {}

impl Hash for ErasedType {
    fn hash<H: Hasher>(&self, state: &mut H) {
        match self.name() {
            Some(name) => {
                b'L'.hash(state);
                name.hash(state);
            }
            None => std::mem::discriminant(self).hash(state),
        }
    }
}

/// How a method is reached: through the receiver's class, through an interface, with no
/// receiver, or the named class's own (a constructor, a private method, a `super` call).
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Invoke {
    Virtual,
    Interface,
    Static,
    Special,
}

/// An erased method: the class that declares it, its encoded name and its erased signature.
#[derive(Clone)]
pub struct MethodRef {
    pub owner: Rc<str>,
    pub owner_is_interface: bool,
    pub name: String,
    pub params: Vec<ErasedType>,
    pub ret: ErasedType,
    /// The signature as a class file spells it, made once with the reference.
    pub desc: String,
    pub kind: Invoke,
}

/// An operation on two numbers of one primitive type, or on two booleans (`And`, `Or`, `Xor`).
/// A shift's distance is an int.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Arith {
    Add,
    Sub,
    Mul,
    Div,
    Rem,
    And,
    Or,
    Xor,
    Shl,
    Shr,
    Ushr,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Relation {
    Lt,
    Le,
    Gt,
    Ge,
    Eq,
    Ne,
}

/// How the two operands of a comparison are compared.
#[derive(Clone)]
pub enum Comparing {
    /// As references: the same object or not; `eq` and `ne`, and `==` of a class, where a `null`
    /// side is tested alone (scalac's `genEqEqPrimitive` and the reference ops of
    /// `genComparisonOp`, `BCodeBodyBuilder.genCond` 1578-1650 at 3.8.4).
    Identity,
    /// As references, the same object or not, where a `null` side is loaded as the other is: `==`
    /// and `!=` of an operand that is no class (an array, whose `equals` is identity), which scalac
    /// compares as `genComparisonOp` does a universal equality (the same lines).
    ArrayEquality,
    /// As numbers of the operands' type, or as booleans for equality. A NaN is in no order
    /// with anything and equal to nothing.
    Numbers,
    /// An `Int` by its sign, the right operand `Int(0)` and not written: the left alone and one
    /// `ifXX`. teq's own tests of what its helpers give (`seqPattern`'s parts, empty for no
    /// match), which no comparison of a program lowers to: a program's `x == 0` is `Numbers`
    /// (`iconst_0; if_icmpXX`, scalac's `genCJUMP`; `BCodeBodyBuilder.genComparisonOp` at 3.8.4
    /// folds no comparison with zero).
    Sign,
    /// By the sign of what this method of the left operand gives for the right one
    /// (`Comparable.compareTo`).
    Ordering(Rc<MethodRef>),
    /// Equal where this static method says so of the two.
    Equality(Rc<MethodRef>),
    /// Two unit values, which are equal.
    Units,
}

/// What a cast does to its operand (`Kind::Cast`), as erasure leaves it.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Cast {
    /// Nothing: erasure dropped the cast, the operand's erased type conforming to the
    /// target's. The node's type is the operand's.
    Erased,
    /// Nothing, of a reference whose target no class tests: `Object`, a function of more
    /// parameters than `Function22` has, and a value class, whose box is tested where the value
    /// is adapted. The node's type is `Object`.
    Unchecked,
    /// The test that a reference is null or an instance of the node's type, a class, an
    /// interface or an array; any other reference throws `ClassCastException`.
    Checked,
    /// The primitive of the node's type out of a reference: zero for null, the content of that
    /// primitive's box, and `ClassCastException` for any other reference.
    Unbox,
    /// A cast to `Nothing`: the operand is evaluated and dropped, then a `ClassCastException`
    /// with the message `Cannot cast to scala.Nothing` is thrown. What follows the node is not
    /// reached; its type is the one that code is written against.
    Nothing,
}

/// What an adaptation does to a value (`Kind::Adapt`), by the type it has and the type wanted.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Adaptation {
    /// The value is dropped.
    Drop,
    /// There was no value: the unit value stands for it.
    Unit,
    /// There was no value: the zero of the primitive wanted stands for it.
    Zero,
    /// A reference as a class it is an instance of by its own class: nothing happens.
    Widen,
    /// A reference as a class it is tested to be null or an instance of; any other reference
    /// throws `ClassCastException`.
    Narrow,
    /// The first character of a string.
    CharOfString,
    /// The string of one character.
    StringOfChar,
    /// The primitive out of a reference: zero for null, the content of that primitive's box, and
    /// `ClassCastException` for any other reference.
    Unbox,
    /// The primitive in its box.
    Box,
    /// A number as another primitive type, by Java's conversions between them.
    Convert,
}

/// A method the lowering makes of a closure's body or of a local definition (lambda lifting): a
/// method of the class that takes no receiver and, in this order, the instance its code runs
/// on, the key of the non-local returns of the def around it, the captured values, then its own
/// parameters. Its name is not here but on the node that names the method (a closure's `target`,
/// a lifted call's `method`).
#[derive(PartialEq)]
pub struct LiftedShape {
    /// The type the instance is taken at, where the code names it.
    pub instance: Option<ErasedType>,
    /// Whether the key is taken, a reference.
    pub key: bool,
    /// The types the captured values are taken at.
    pub captured: Vec<ErasedType>,
    pub params: Vec<ErasedType>,
    pub ret: ErasedType,
}

impl LiftedShape {
    /// Everything the method takes, in its order.
    pub fn takes(&self) -> Vec<ErasedType> {
        let mut all: Vec<ErasedType> = self.instance.iter().cloned().collect();
        if self.key {
            all.push(ErasedType::object());
        }
        all.extend(self.captured.iter().cloned());
        all.extend(self.params.iter().cloned());
        all
    }
}

/// What a lifted method a `LiftedCall` calls was lifted from.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum LiftedFrom {
    /// A local definition: a method of the class being written.
    Def,
    /// A local lazy val, its accessor: a method of the class whose code declares the val, taking
    /// the val's holder last.
    LazyAccessor,
    /// A local lazy val, its initialiser, as the accessor.
    LazyInitialiser,
    /// The getter of the default of a local definition's parameter (by its flattened position): a method of the class
    /// being written, taking the definition's captures, then the parameters before the default's clause.
    Default(u32),
}

/// A captured value as the code of a lifted method names it: the local `sym` of the declared
/// type `ty`, held in its reference cell where `cell`; where `key`, not the local but the key of
/// the non-local returns that travels with the local lazy val `sym`.
#[derive(Clone, PartialEq)]
pub struct Capture {
    pub sym: SymId,
    pub cell: bool,
    pub ty: ErasedType,
    pub key: bool,
}

#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug)]
pub struct LirId(pub u32);

/// A temporary of the lowering (`Kind::Let`, `Kind::Temp`), numbered per method by `Body::temp`.
#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug)]
pub struct TempId(pub u32);

/// A labelled block of the lowering (`Kind::Labeled`, `Kind::Break`), numbered per method by
/// `Body::label`.
#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug)]
pub struct LabelId(pub u32);

/// Nodes in order, a slice of `Body::lists`.
#[derive(Clone, Copy, Debug)]
pub struct List {
    pub start: u32,
    pub len: u32,
}

pub struct Node {
    pub kind: Kind,
    /// The erased type of the value the node leaves, `ErasedType::V` for none.
    pub ty: ErasedType,
    /// The expression of the typed IR the node is the whole of, whose position its code takes.
    pub of: Option<Place>,
}

/// Where a node's code takes its line: the expression of the typed IR the node is the whole of,
/// whose span is the position; the point of the span whose line it is (a selection's member's
/// name, past its receiver); and whether it is a call, whose arguments the typer made, which
/// have the call's span, take the line of its end. `held`: the node is such an argument of the
/// call around it: its `point` is that call's end, and nothing under it takes a line of its own
/// (`Gen::prepare_held`).
#[derive(Clone, Copy)]
pub struct Place {
    pub expr: TExprId,
    pub point: u32,
    pub call: bool,
    pub held: bool,
}

#[derive(Clone)]
pub enum Kind {
    Int(i32),
    Long(i64),
    Float(f32),
    Double(f64),
    Bool(bool),
    Char(u16),
    /// A string constant, by its text.
    Str(Rc<str>),
    Unit,
    /// The null reference: the null literal, or a null the lowering makes.
    Null,
    /// A local or a parameter held in the method's frame, read at the node's type: its value,
    /// or the reference cell that holds it.
    Local(SymId),
    /// A parameter of the method by its position among its parameters (`MethodDef::params`; the
    /// receiver is none of them): what a body the back end composes was given, whose parameters
    /// have no symbol, and a value the method takes by its role (`ParamRole`).
    Param(u32),
    /// Statements in order, then the result, whose value is the block's. The locals declared in
    /// it end with it.
    Block { stmts: List, result: LirId },
    /// A local declared with its first value. `cell`, for a local that a closure captures and
    /// that is assigned, is the type declared for it: the value held is then its reference cell.
    Val { sym: SymId, init: LirId, cell: Option<ErasedType> },
    /// A local held as its value assigned.
    Assign { sym: SymId, value: LirId },
    /// The instance of an object, by its class's name, at the node's type: the class's own, or
    /// a type the class implements (a given object's declared type), taken with no check.
    Module(Rc<str>),
    /// The class value of the erased type: a class's or an interface's, an array's (its
    /// descriptor holds the dimensions), a primitive's, and `Unit`'s for `V`. The class-file
    /// writer reads a primitive's from its box's class.
    ClassOf(ErasedType),
    /// The instance the method runs on, at the node's type.
    This,
    /// A field of an instance read, named on the class `owner`.
    Field { receiver: LirId, owner: Rc<str>, name: Rc<str> },
    /// An operation on two values of the node's type.
    Binary { op: Arith, left: LirId, right: LirId },
    /// A number negated.
    Neg(LirId),
    /// A boolean negated.
    Not(LirId),
    /// Both hold; the second is evaluated only where the first holds.
    And(LirId, LirId),
    /// One holds; the second is evaluated only where the first does not.
    Or(LirId, LirId),
    /// A boolean: the relation between two operands.
    Compare { relation: Relation, how: Comparing, left: LirId, right: LirId },
    /// The runtime's helper applied: the arguments are evaluated in order, then the helper's
    /// object, which is not an operand.
    Helper { method: Rc<MethodRef>, args: List },
    /// `then` where the condition holds, `otherwise` where it does not; with no `otherwise`
    /// nothing is left.
    If { cond: LirId, then: LirId, otherwise: Option<LirId> },
    /// The body, for as long as the condition holds before it; with no condition, for ever (dotty's
    /// `WhileDo(EmptyTree, body)`, which only the compiler makes: nothing follows it).
    While { cond: Option<LirId>, body: LirId },
    /// The exception thrown. Nothing follows it: the node's type is the one its place wants.
    Throw(LirId),
    /// The def's result: the value is returned.
    Return(LirId),
    /// The def's body from where a self tail call starts it again, at the body's type and position.
    /// After the receiver becomes `this`, the arguments become these declared parameters in order
    /// (`Kind::Local`).
    TailLoop { params: Rc<[SymId]>, body: LirId },
    /// The def called by itself where it loops, in return position or in a tail position of a
    /// `return`'s value: the receiver where another instance is called, then the arguments, in
    /// order; they become `this` and the parameters, and the call jumps to its enclosing
    /// `TailLoop`. Nothing follows it: the node's type is the one its place wants, the operands
    /// under it dropped; as a condition (`&&`'s or `||`'s right operand) nothing tests it.
    SelfTailCall { receiver: Option<LirId>, args: List },
    /// A field of an instance assigned.
    FieldStore { receiver: LirId, owner: Rc<str>, name: Rc<str>, value: LirId },
    /// A class's static field read.
    StaticField { owner: Rc<str>, name: Rc<str> },
    /// A class's static field assigned, the value at the field's type. No value.
    StaticFieldStore { owner: Rc<str>, name: Rc<str>, value: LirId },
    /// A class's static field assigned `value`, at the field's type, as an expression: the node's value is the one
    /// stored, evaluated once. A writer with an operand stack keeps a copy of it under the store (the JVM's `dup`, or
    /// `dup2` for a `Long` or a `Double`, then `putstatic`); one that holds values in registers or variables (LLVM's
    /// SSA values, JavaScript's variables) stores the value it computed and gives that same value on, never a read of
    /// the field again.
    StaticFieldSet { owner: Rc<str>, name: Rc<str>, value: LirId },
    /// A call of a method on a receiver: the receiver, then the arguments as they are written,
    /// each at the type its parameter takes. `at` is the class the reference names where that
    /// is the receiver's and not the declaring one's (dotty's `receiverClass`), with whether it
    /// is an interface. `order`, where the method takes its parameters in another order than
    /// the arguments are written and evaluated in (a right-associative extension), is the
    /// argument each parameter takes.
    Call { method: Rc<MethodRef>, at: Option<(Rc<str>, bool)>, receiver: LirId, args: List, order: Option<Rc<[usize]>> },
    /// `super.m(..)`: the method `method` names, the named class's own, called on the receiver
    /// with no dispatch on its class; receiver and arguments as `Call` has them. `place` is the
    /// end of the call in its source file, which orders the interfaces a class file lists for
    /// the super calls of its code (the class's interface step, `super_call_key`); a NIR writer reads none.
    SuperCall { method: Rc<MethodRef>, receiver: LirId, args: List, order: Option<Rc<[usize]>>, place: Option<(FileId, u32)> },
    /// A new instance of the class `ctor` is the constructor of, the constructor run on it over
    /// the arguments, each a value its parameter takes: at the parameter's type, or as the scope
    /// holds it (what a lifted class captures, an inner class's enclosing instance), at a type
    /// the parameter's takes. `touch` is the companion object that is initialised before the
    /// instance is made.
    New { touch: Option<Rc<str>>, ctor: Rc<MethodRef>, args: List },
    /// The constructor `ctor` run on the instance being made, over the arguments at its
    /// parameters' types: a superclass's, or another of the class's own, in a constructor.
    InitCall { ctor: Rc<MethodRef>, args: List },
    /// Written as its operand and nothing else: a walk that asks how control leaves a node
    /// (whether code goes on after it, whether it leaves the method) asks the operand; a
    /// comparison with `null` reads the node itself (a null it holds is loaded).
    ///
    /// The operand's value as the node's, with no operation: an expression that is its operand
    /// seen at the node's type, which the operand's type represents as the node's does (a value
    /// class's instance made of its constructor's argument, held as that underlying value; a
    /// default argument that is its expression where the class has no getter; a null that an
    /// ascription holds, dotty's `Typed` over the literal; an inline method's expansion in a
    /// condition, dotty's `Typed` over the method's result). A condition does not look into it:
    /// its value is tested.
    Typed(LirId),
    /// A call of a method that takes no receiver: the arguments as `Call` has them.
    StaticCall { method: Rc<MethodRef>, args: List, order: Option<Rc<[usize]>> },
    /// A new array, of the node's type (an array class), that holds the items in order, each
    /// evaluated at the type of its elements. The class-file writer makes the array before it
    /// evaluates the items, which nothing observes.
    ArrayOf { element: ErasedType, items: List },
    /// An element of an array read: the array, then the index, an `Int`. The node's type is the
    /// type of the array's elements.
    ArrayLoad { array: LirId, index: LirId },
    /// An element of an array assigned: the array, then the index, an `Int`, then the value, at
    /// the type of the array's elements. No value.
    ArrayStore { array: LirId, index: LirId, value: LirId },
    /// The number of elements of an array, an `Int`.
    ArrayLength(LirId),
    /// A new array of the array's type holding its elements.
    ArrayClone(LirId),
    /// A new array of the node's type with `length` elements, an `Int`, each the zero of the
    /// type of its elements (null for a reference).
    NewArray { element: ErasedType, length: LirId },
    /// `value.asInstanceOf[T]`, by what the cast does (`Cast`).
    Cast { value: LirId, op: Cast },
    /// `value` as a string, as `java.lang.String.valueOf` makes one of a value of its type: a
    /// primitive's text (a `Byte`'s and a `Short`'s as an `Int`'s), `()` for no value, a
    /// `String` as it is (a null one stays null), another reference's `toString`, and `null`
    /// for a null one.
    StringOf { value: LirId },
    /// The concatenation of the parts, in order, in the calls scalac's back end makes of it
    /// (`Gen::concat`): a call takes the parts from its first to the next call's (`calls`: where
    /// each call after the first begins). A call's operands are evaluated left to right; then
    /// each is made the string Java's string conversion gives a value of its type (a primitive's
    /// text, `null` for a null reference, a `String` or else its `toString`) and the call's
    /// string is made, before the next call's first operand is evaluated; more than one call's
    /// strings are joined last. A part that is a `Str` is text of the result and no operand of
    /// its call, unless `operands` lists it: a text that holds `\u{1}` or `\u{2}`, or one past
    /// the text a call holds.
    Concat { parts: List, calls: Rc<[u32]>, operands: Rc<[u32]> },
    /// `try`: the body; where it throws, the cases (`Catch`); the finalizer, which runs on every
    /// way out.
    Try { body: LirId, catch: Option<Catch>, finalizer: Option<LirId> },
    /// The body's value, evaluated holding the monitor of the object `lock`, which is evaluated
    /// first; the monitor is released on every way out of the body, a throw and a `return`
    /// included.
    Synchronized { lock: LirId, body: LirId },
    /// A value of the type `from` as one of the node's type: dropped, the unit value or a zero
    /// for none, a cast, a box or its content, a primitive conversion (`Gen::write_adaptation`).
    Adapt { value: LirId, from: ErasedType, how: Adaptation },
    /// A function object: an instance of the interface of `method` whose `method` calls the
    /// lifted method `target` with the captured values, then its own arguments, and gives its
    /// result. `captures` are those values as `target` takes them (the instance, the key, the
    /// captured ones), evaluated here in that order. The node's type is the interface. `target` is
    /// static, of the class being written, named where the closure is lowered as dotty's
    /// LambdaLift names it in the unit: one method however often the node is written.
    Closure { captures: List, method: Rc<MethodRef>, target: Rc<MethodRef> },
    /// A call of a lifted method (`from`): a local definition's, the getter of its default, or the
    /// accessor or the initialiser of a local lazy val. `method` is static, of the class being
    /// written or, for a lazy val's, of the class declaring the val, and named as `LambdaLift` names
    /// it; the call passes the captured values as `Closure` has them, then the arguments as `Call`
    /// has them.
    LiftedCall { method: Rc<MethodRef>, from: LiftedFrom, captures: List, args: List, order: Option<Rc<[usize]>> },
    /// The temporary declared with the value of `init`; it lives to the end of the block that
    /// holds this node. No value.
    Let { temp: TempId, init: LirId },
    /// The slots of the temporary taken here, before the `Let` that gives it its value, of the type `ty` (two for a
    /// long or a double): a definition whose own slot comes before its right side's (dotty's `val $1` of a pattern
    /// definition, `Gen::lower_tuple_definition`; the one variable of its general match, `Kind::LocalAt`), as dotty
    /// makes a val's local before it loads the right side (`getOrMakeLocal`, BCodeBodyBuilder.scala 331-339 at
    /// 3.8.4). No value.
    Reserve { temp: TempId, ty: ErasedType },
    /// The local `sym`, of the type `ty`, held from here in the slot of the temporary: the one variable of a
    /// pattern definition's general match, `val x = rhs match { case pat => x }`, whose slot a `Reserve` took
    /// before its right side and a `Let` filled (`Gen::lower_variables_definition`); the pattern's own binder of
    /// the same symbol, inside the match, holds another. No value, no instruction.
    LocalAt { sym: SymId, temp: TempId, ty: ErasedType },
    /// A new value of the temporary a `Let` made. No value.
    SetTemp { temp: TempId, value: LirId },
    /// A boolean: a lazy member's container, the field `field` of the class `owner` on `object`, set to `new` where
    /// it holds `expected`, at once (dotty's `casFlag` over the field, LazyVals.scala 365-369). The field is an
    /// `Object`; how the operation is spelled is the writer's (the JVM's: the field's `VarHandle`, which the class's
    /// lazy member holds).
    LazyCas { object: LirId, owner: Rc<str>, field: Rc<str>, expected: LirId, new: LirId },
    /// The value of the temporary.
    Temp(TempId),
    /// A boolean: whether the reference is an instance of the class, interface or array class
    /// `class`; false for null.
    Is { value: LirId, class: Rc<str> },
    /// The body's value, or the value a `Break` to `label` inside it leaves the block with.
    Labeled { label: LabelId, body: LirId },
    /// The labelled block `label` left with `value`, none where the block leaves nothing.
    /// Nothing follows it: the node's type is the one its place wants. A conditional with no
    /// `otherwise` whose `then` is a `Break` without a value is a jump on the condition.
    Break { label: LabelId, value: Option<LirId> },
    /// The body of the case one of whose keys is the scrutinee's value, else `default`'s: the scrutinee, an `Int`, is
    /// evaluated once, then the one body chosen. No key stands in two cases (`Body::switch` makes the node). The
    /// node's value is the chosen body's, at the node's type; a body that leaves (`Return`, `Throw`, a `Break` out)
    /// leaves none, and no body falls into the next. A body that is a `Break` without a value is a jump to its
    /// label. Bodies are written in the order of the cases, then the default. How the choice is spelled is the
    /// writer's (the JVM's: `tableswitch` or `lookupswitch`, `classfile::switch_layout`).
    Switch { scrutinee: LirId, cases: Rc<[SwitchCase]>, default: LirId },
    /// A form the target has no translation of: the program is refused here, with the
    /// refusal's message, and nothing is evaluated. No value.
    Refused(Rc<Failure>),
}

/// A lower-time failure keeps its source position when it has one. A write-time failure
/// takes the context of each visit to the node in a held method.
#[derive(Clone, Copy)]
pub enum Report {
    Lower(Option<(FileId, crate::source::Span)>),
    Write,
}

pub struct Failure {
    pub reason: Refusal,
    pub report: Report,
}

impl Failure {
    pub fn new(reason: Refusal, report: Report) -> Rc<Self> {
        Rc::new(Self { reason, report })
    }
}

/// A reason for refusing a lowered operation, or a fault reported directly by its generator.
#[derive(Clone, PartialEq, Eq, Debug)]
pub enum Refusal {
    /// A class or writer fault reported at its gate.
    Message(String),
    MissingRuntimeHelper(&'static str),
    ValueClassWithoutAccessor,
    InvalidClassConstant,
    InvalidClassLiteralType,
    UnwritableReference { member: Box<str>, declaring: Box<str>, enclosing: Box<str> },
    UnknownReturnTarget,
    AssignmentOutsideScope,
    LocalDefaultWithoutBody,
    DefaultBeforeGetterArguments,
    ThisOutsideInstance,
    LazyReturnWithoutKey,
    ReturnWithoutKey,
    UnsupportedSuperCall,
    StringConstantTooLong,
    TypeNameTooLong,
    /// JavaScript interop: `js.Dynamic`, a JavaScript import or global, an object literal.
    JavaScriptInterop,
    /// A member of a JavaScript type.
    JavaScriptMember,
    /// An instance of a JavaScript class made.
    JavaScriptClass,
    /// A member with no `@jvm` template or body, by its name and the class that declares it
    /// where the build knows it.
    NoJvmBody { name: Rc<str>, owner: Option<Rc<str>> },
    /// A template text of the typer's that is JavaScript's alone.
    JavaScriptTemplate(Rc<str>),
    /// An enum's lookup (`values`, `valueOf`, `fromOrdinal`) on a value whose companion is not known.
    EnumLookupWithoutCompanion,
    /// A partial function literal in a build whose runtime has no `PartialFunctionImpl`.
    PartialFunctionWithoutRuntimeClass,
    /// A `@jvm` template's stack code no tree is read from, or one whose instructions do not take the
    /// values the use gives them: what is named (`instruction`, `placeholder`, `method reference`,
    /// `field reference`, `runtime call`), the item and the text.
    Template { what: &'static str, item: Rc<str>, text: Rc<str> },
    /// A template's new array of the use's type, which is no array's.
    NewArrayOfUnknownElement,
    /// `super.m(..)` of a program's member that carries its own `@jvm` template, which stands for every call of
    /// it: no class file method of it is the super call's.
    SuperCallOfOwnTemplate { member: Rc<str> },
    /// An enum case's call of its enum's constructor that passes none of the enum's arguments.
    EnumCaseWithoutArguments,
    /// A class's call of its superclass's constructor, which takes arguments, that the typer left without them.
    SuperCallWithoutArguments,
    /// A class's arguments to a trait that do not match the trait's parameters.
    TraitArgumentsMismatch,
    /// A by-name parameter's default whose getter returns the value while the parameter is read as a
    /// function: a class file with no Scala signature, where scalac sees no default at all.
    ByNameDefaultWithoutSignature,
    /// A default of a constructor whose owner is no class.
    DefaultOfConstructorOfNoClass,
    /// A new instance through a secondary constructor whose owner is no class.
    SecondaryConstructorOfNoClass,
    /// A default of a method of a library's value class whose companion's class file has no
    /// getter for it (`m$default$N$extension`), which scalac writes for every one.
    ValueClassDefaultWithoutGetter,
    /// A constructor's default whose getter takes a local the method being written does not hold:
    /// a local class's local companion, a capture of the class (a secondary constructor's default
    /// created away from the defining body; scalac passes the companion's holder along, which
    /// the typed tree does not name yet).
    LocalNotInScope(Rc<str>),
    /// A constructor's default of a local class that captures a value no local holds.
    DefaultCaptureOfThisKind,
    /// A constructor's default of an inner class whose enclosing instance the method being
    /// written does not hold.
    InstanceNotInScope(Rc<str>),
    /// Varargs in a build whose library has no `ArraySeq` teq reads (a Scala 2 scala-library alone
    /// on the class path).
    VarargsWithoutArraySeq,
    RepeatedEntryWithoutArraySeq,
    LocalDefWithoutBody,
    LazyMemberWithoutInitializer,
    /// An assignment to a target that is no local, field or member.
    AssignmentTarget,
    /// A Java instance's field assigned with no receiver, which the typer does not make: an
    /// internal error.
    JavaFieldWithoutReceiver(Rc<str>),
    /// A read of an `inline val` with no constant type, which `InlineVals` refuses first.
    InlineValWithoutConstant(Rc<str>),
}

impl Refusal {
    pub fn on_lower(self, at: Option<(FileId, crate::source::Span)>) -> Rc<Failure> {
        Failure::new(self, Report::Lower(at))
    }

    pub fn on_write(self) -> Rc<Failure> {
        Failure::new(self, Report::Write)
    }

    /// The refusal as a back end reports it.
    pub fn message(&self) -> String {
        match self {
            Refusal::Message(text) => text.clone(),
            Refusal::MissingRuntimeHelper(name) => format!("the runtime helper {} is missing", name),
            Refusal::ValueClassWithoutAccessor => "the underlying value of a value class without an accessor".to_string(),
            Refusal::InvalidClassConstant => "internal error: a class constant whose type is no `Class[T]`".to_string(),
            Refusal::InvalidClassLiteralType => "internal error: a class constant of no class type".to_string(),
            Refusal::UnwritableReference { member, declaring, enclosing } => format!("Unable to emit reference to {} in {}, {} is not accessible in {}", member, declaring, declaring, enclosing),
            Refusal::UnknownReturnTarget => "internal error: a return out of a closure whose def is not known".to_string(),
            Refusal::AssignmentOutsideScope => "assignment to a local that is not in scope".to_string(),
            Refusal::LocalDefaultWithoutBody => "the default of a local def without a body".to_string(),
            Refusal::DefaultBeforeGetterArguments => "the default of a right-associative extension's receiver, whose getter takes the arguments of a clause the call gives after it".to_string(),
            Refusal::ThisOutsideInstance => "`this` outside of an instance".to_string(),
            Refusal::LazyReturnWithoutKey => "a non-local return of a lazy val whose method makes no key".to_string(),
            Refusal::ReturnWithoutKey => "a non-local return of a def that makes no key".to_string(),
            Refusal::UnsupportedSuperCall => "not supported on the JVM yet: this super call".to_string(),
            Refusal::StringConstantTooLong => "String constant is too long for the JVM".to_string(),
            Refusal::TypeNameTooLong => "Type name is too long for the JVM".to_string(),
            Refusal::JavaScriptInterop => "JavaScript interop".to_string(),
            Refusal::JavaScriptMember => "a member of a JavaScript type".to_string(),
            Refusal::JavaScriptClass => "a JavaScript class".to_string(),
            Refusal::NoJvmBody { name, owner: Some(owner) } => format!("no @jvm intrinsic or body for {} of {}", name, owner),
            Refusal::NoJvmBody { name, owner: None } => format!("no @jvm intrinsic or body for {}", name),
            Refusal::JavaScriptTemplate(text) => format!("the JavaScript template {}", text),
            Refusal::EnumLookupWithoutCompanion => "an enum lookup whose companion is not known".to_string(),
            Refusal::PartialFunctionWithoutRuntimeClass => "the runtime class PartialFunctionImpl is missing".to_string(),
            Refusal::Template { what, item, text } => format!("the {} {} of {}", what, item, text),
            Refusal::NewArrayOfUnknownElement => "a new array of an element type only a ClassTag knows".to_string(),
            Refusal::SuperCallOfOwnTemplate { member } => format!("not supported on the JVM yet: a super call of {}, which carries its own `@jvm` template", member),
            Refusal::EnumCaseWithoutArguments => "an enum case without the arguments of its enum".to_string(),
            Refusal::SuperCallWithoutArguments => "a call of the superclass's constructor without the arguments it takes".to_string(),
            Refusal::TraitArgumentsMismatch => "the arguments of a trait that its parameters do not match".to_string(),
            Refusal::ByNameDefaultWithoutSignature => "the default of a by-name parameter of a class file without its Scala signature".to_string(),
            Refusal::DefaultOfConstructorOfNoClass => "the default of a constructor that is not in a class".to_string(),
            Refusal::SecondaryConstructorOfNoClass => "a secondary constructor that is not in a class".to_string(),
            Refusal::ValueClassDefaultWithoutGetter => "a default argument of a value class's extension method without its getter".to_string(),
            Refusal::LocalNotInScope(name) => format!("the local {} is not in scope of the generated method", name),
            Refusal::DefaultCaptureOfThisKind => "a default argument of a local class that captures this kind of value".to_string(),
            Refusal::InstanceNotInScope(name) => format!("the instance of {} where the generated method has none", name),
            Refusal::LocalDefWithoutBody => "a local def without a body".to_string(),
            Refusal::LazyMemberWithoutInitializer => "a lazy member without an initialiser".to_string(),
            Refusal::RepeatedEntryWithoutArraySeq => "a repeated parameter of the entry point without ArraySeq".to_string(),
            Refusal::VarargsWithoutArraySeq => "varargs without ArraySeq".to_string(),
            Refusal::AssignmentTarget => "assignment to this kind of target".to_string(),
            Refusal::JavaFieldWithoutReceiver(name) => format!("internal error: the Java field {} assigned with no receiver", name),
            Refusal::InlineValWithoutConstant(name) => format!("internal error: the inline val {} has no constant type (InlineVals refuses it)", name),
        }
    }
}

/// A case of a `Switch`: its keys, one or more, and its body.
#[derive(Clone)]
pub struct SwitchCase {
    pub keys: Rc<[i32]>,
    pub body: LirId,
}

/// A `try`'s cases as dotty's TryCatchPatterns leaves them (`Gen::lower_catch`): a handler for each
/// leading case a catch takes by the class of what it catches, then, where cases are left, one of
/// `java/lang/Throwable` whose body matches them and throws the exception again. A handler's body
/// leaves the `try` by a `Break` to `done` with the try's value (none for a `try` that leaves
/// nothing), or throws.
#[derive(Clone)]
pub struct Catch {
    pub done: LabelId,
    pub handlers: Rc<[ExceptionHandler]>,
}

/// A handler of a `try` (`Catch`): its body run for an exception of the class `class`, which it
/// holds as `caught` says.
#[derive(Clone)]
pub struct ExceptionHandler {
    pub class: Rc<str>,
    pub caught: Caught,
    pub body: LirId,
}

/// How a handler holds the exception it takes: dropped (dotty's `NamelessEH`), in the local of the
/// case's binder (`BoundEH`), or in a temporary, the binder TryCatchPatterns makes for the cases
/// matched in one handler.
#[derive(Clone, Copy)]
pub enum Caught {
    Dropped,
    Local(SymId),
    Temp(TempId),
}

/// Where a method's tree begins in its class's buffers (`Body`).
#[derive(Clone, Copy, Default)]
pub struct MethodStart {
    nodes: usize,
    lists: usize,
}

/// The trees of a class's methods, one after another in two buffers: `start` is the method being lowered or written,
/// and a node's or a list's number counts from it.
#[derive(Default)]
pub struct Body {
    nodes: Vec<Node>,
    lists: Vec<LirId>,
    pub start: MethodStart,
    temps: u32,
    labels: u32,
}

impl Body {
    /// The next method's tree begins where the buffers end.
    pub fn begin_method(&mut self) {
        self.start = MethodStart { nodes: self.nodes.len(), lists: self.lists.len() };
        self.temps = 0;
        self.labels = 0;
    }

    pub fn clear(&mut self) {
        self.nodes.clear();
        self.lists.clear();
        self.begin_method();
    }

    pub fn lists(&self) -> &[LirId] {
        &self.lists[self.start.lists..]
    }

    pub fn temp(&mut self) -> TempId {
        self.temps += 1;
        TempId(self.temps - 1)
    }

    pub fn label(&mut self) -> LabelId {
        self.labels += 1;
        LabelId(self.labels - 1)
    }

    pub fn list(&mut self, items: &[LirId]) -> List {
        let start = (self.lists.len() - self.start.lists) as u32;
        self.lists.extend_from_slice(items);
        List { start, len: items.len() as u32 }
    }

    pub fn push(&mut self, kind: Kind, ty: ErasedType) -> LirId {
        self.nodes.push(Node { kind, ty, of: None });
        LirId((self.nodes.len() - self.start.nodes - 1) as u32)
    }

    pub fn node(&self, id: LirId) -> &Node {
        &self.nodes[self.start.nodes + id.0 as usize]
    }

    pub fn node_mut(&mut self, id: LirId) -> &mut Node {
        &mut self.nodes[self.start.nodes + id.0 as usize]
    }

    pub fn ty(&self, id: LirId) -> &ErasedType {
        &self.node(id).ty
    }

    /// The kind of code at `id`, looking through a def's loop head to the body it starts.
    pub fn body_kind(&self, id: LirId) -> &Kind {
        match &self.node(id).kind {
            Kind::TailLoop { body, .. } => &self.node(*body).kind,
            kind => kind,
        }
    }

    fn items(&self, list: List) -> impl Iterator<Item = LirId> + '_ {
        self.lists()[list.start as usize..(list.start + list.len) as usize].iter().copied()
    }

    /// Appends the nodes the node evaluates in the order it lists them. A closure evaluates its
    /// captures (its body is another method's). Every kind is listed so that a new one is classified.
    pub fn operands_into(&self, id: LirId, out: &mut Vec<LirId>) {
        match &self.node(id).kind {
            Kind::Int(_) | Kind::Long(_) | Kind::Float(_) | Kind::Double(_) | Kind::Bool(_) | Kind::Char(_) | Kind::Str(_) | Kind::Unit | Kind::Null => {}
            Kind::Local(_) | Kind::Param(_) | Kind::Module(_) | Kind::ClassOf(_) | Kind::This | Kind::StaticField { .. } => {}
            Kind::Temp(_) | Kind::Reserve { .. } | Kind::LocalAt { .. } | Kind::Refused(_) => {}
            Kind::Block { stmts, result } => {
                out.extend(self.items(*stmts));
                out.push(*result);
            }
            Kind::Val { init: value, .. } | Kind::Assign { value, .. } | Kind::StaticFieldStore { value, .. } | Kind::Let { init: value, .. } | Kind::SetTemp { value, .. } => out.push(*value),
            Kind::StaticFieldSet { value, .. } => out.push(*value),
            Kind::Field { receiver: value, .. } | Kind::Neg(value) | Kind::Not(value) | Kind::Throw(value) | Kind::Return(value) => out.push(*value),
            Kind::Typed(value) | Kind::ArrayLength(value) | Kind::ArrayClone(value) | Kind::NewArray { length: value, .. } => out.push(*value),
            Kind::Cast { value, .. } | Kind::StringOf { value } | Kind::Adapt { value, .. } | Kind::Is { value, .. } => out.push(*value),
            Kind::LazyCas { object, expected, new, .. } => out.extend([*object, *expected, *new]),
            Kind::TailLoop { body, .. } | Kind::Labeled { body, .. } => out.push(*body),
            Kind::Binary { left, right, .. } | Kind::Compare { left, right, .. } | Kind::And(left, right) | Kind::Or(left, right) => out.extend([*left, *right]),
            Kind::ArrayLoad { array, index } => out.extend([*array, *index]),
            Kind::ArrayStore { array, index, value } => out.extend([*array, *index, *value]),
            Kind::FieldStore { receiver, value, .. } => out.extend([*receiver, *value]),
            Kind::Synchronized { lock, body, .. } => out.extend([*lock, *body]),
            Kind::While { cond, body } => {
                out.extend(*cond);
                out.push(*body);
            }
            Kind::If { cond, then, otherwise } => {
                out.extend([*cond, *then]);
                out.extend(*otherwise);
            }
            Kind::Helper { args, .. } | Kind::New { args, .. } | Kind::InitCall { args, .. } | Kind::StaticCall { args, .. } => out.extend(self.items(*args)),
            Kind::ArrayOf { items, .. } | Kind::Concat { parts: items, .. } => out.extend(self.items(*items)),
            Kind::Call { receiver, args, .. } | Kind::SuperCall { receiver, args, .. } => {
                out.push(*receiver);
                out.extend(self.items(*args));
            }
            Kind::SelfTailCall { receiver, args } => {
                out.extend(*receiver);
                out.extend(self.items(*args));
            }
            Kind::Closure { captures, .. } => out.extend(self.items(*captures)),
            Kind::LiftedCall { captures, args, .. } => {
                out.extend(self.items(*captures));
                out.extend(self.items(*args));
            }
            Kind::Try { body, catch, finalizer, .. } => {
                out.push(*body);
                out.extend(catch.iter().flat_map(|c| c.handlers.iter().map(|h| h.body)));
                out.extend(*finalizer);
            }
            Kind::Break { value, .. } => out.extend(*value),
            Kind::Switch { scrutinee, cases, default } => {
                out.push(*scrutinee);
                out.extend(cases.iter().map(|c| c.body));
                out.push(*default);
            }
        }
    }

    pub fn operands(&self, id: LirId) -> Vec<LirId> {
        let mut out = Vec::new();
        self.operands_into(id, &mut out);
        out
    }

    /// Whether a `return` of the method stands in the node's code, from where it leaves through
    /// every finalizer and monitor exit around it.
    pub fn holds_return(&self, id: LirId) -> bool {
        matches!(self.node(id).kind, Kind::Return(_)) || self.operands(id).into_iter().any(|o| self.holds_return(o))
    }

    /// Whether a `return` of the method leaves through the node: a `try` with a finalizer whose
    /// body or cases hold one, a `synchronized` block whose body does (`Body::holds_return`).
    /// Whether a `try` is the node or stands under it, as dotty's `mayCleanStack` finds one in a finalizer
    /// (BCodeSyncAndTry.scala 466-469): a closure's or a lifted def's body, a method of its own, is not under it.
    pub fn holds_try(&self, id: LirId) -> bool {
        matches!(self.node(id).kind, Kind::Try { .. }) || self.operands(id).into_iter().any(|o| self.holds_try(o))
    }

    pub fn returns_through(&self, id: LirId) -> bool {
        match self.body_kind(id) {
            Kind::Try { body, catch, finalizer: Some(_), .. } => {
                self.holds_return(*body) || catch.iter().flat_map(|c| c.handlers.iter()).any(|h| self.holds_return(h.body))
            }
            Kind::Synchronized { body, .. } => self.holds_return(*body),
            _ => false,
        }
    }
}

/// The nodes of a body a back end composes itself, where no typed IR stands behind the method
/// (a companion's `apply`, a bridge, a forwarder): each is made with the type it has.
impl Body {
    pub fn this(&mut self, ty: ErasedType) -> LirId {
        self.push(Kind::This, ty)
    }

    pub fn int(&mut self, v: i32) -> LirId {
        self.push(Kind::Int(v), ErasedType::I)
    }

    pub fn bool(&mut self, v: bool) -> LirId {
        self.push(Kind::Bool(v), ErasedType::Z)
    }

    pub fn unit(&mut self) -> LirId {
        self.push(Kind::Unit, ErasedType::V)
    }

    /// The string constant, at the string type `ty`.
    pub fn text(&mut self, text: &Rc<str>, ty: ErasedType) -> LirId {
        self.push(Kind::Str(text.clone()), ty)
    }

    pub fn field(&mut self, receiver: LirId, owner: &Rc<str>, name: &str, ty: ErasedType) -> LirId {
        self.push(Kind::Field { receiver, owner: owner.clone(), name: Rc::from(name) }, ty)
    }

    pub fn store(&mut self, receiver: LirId, owner: &Rc<str>, name: &str, value: LirId) -> LirId {
        self.push(Kind::FieldStore { receiver, owner: owner.clone(), name: Rc::from(name), value }, ErasedType::V)
    }

    /// A new instance through `ctor`, no companion initialised first.
    pub fn make(&mut self, ctor: &Rc<MethodRef>, args: &[LirId]) -> LirId {
        let args = self.list(args);
        self.push(Kind::New { touch: None, ctor: ctor.clone(), args }, ErasedType::L(ctor.owner.clone()))
    }

    pub fn init(&mut self, ctor: &Rc<MethodRef>, args: &[LirId]) -> LirId {
        let args = self.list(args);
        self.push(Kind::InitCall { ctor: ctor.clone(), args }, ErasedType::V)
    }

    /// A call on `receiver` of the method as the reference names it, the arguments in its order.
    pub fn call(&mut self, method: &Rc<MethodRef>, receiver: LirId, args: &[LirId]) -> LirId {
        let args = self.list(args);
        self.push(Kind::Call { method: method.clone(), at: None, receiver, args, order: None }, method.ret.clone())
    }

    /// The statements in order, then `result`.
    pub fn seq(&mut self, stmts: &[LirId], result: LirId) -> LirId {
        let stmts = self.list(stmts);
        let ty = self.ty(result).clone();
        self.push(Kind::Block { stmts, result }, ty)
    }

    pub fn ret(&mut self, value: LirId) -> LirId {
        self.push(Kind::Return(value), ErasedType::V)
    }

    /// The instance of the object whose class is `class`.
    pub fn module(&mut self, class: &Rc<str>) -> LirId {
        self.push(Kind::Module(class.clone()), ErasedType::L(class.clone()))
    }

    pub fn static_call(&mut self, method: &Rc<MethodRef>, args: &[LirId]) -> LirId {
        let args = self.list(args);
        self.push(Kind::StaticCall { method: method.clone(), args, order: None }, method.ret.clone())
    }

    pub fn compare(&mut self, relation: Relation, how: Comparing, left: LirId, right: LirId) -> LirId {
        self.push(Kind::Compare { relation, how, left, right }, ErasedType::Z)
    }

    /// `then` where `cond` holds; nothing is left.
    pub fn when(&mut self, cond: LirId, then: LirId) -> LirId {
        self.push(Kind::If { cond, then, otherwise: None }, ErasedType::V)
    }

    /// The `Switch` over `scrutinee` at the type `ty`: the one way a switch is made, which refuses a key that stands
    /// in two places or a case with none, as dotty's back end does (`emitSWITCH`'s "duplicate keys in SWITCH").
    pub fn switch(&mut self, scrutinee: LirId, cases: Vec<SwitchCase>, default: LirId, ty: ErasedType) -> LirId {
        assert!(cases.iter().all(|c| !c.keys.is_empty()), "a switch's case with no key");
        let mut keys: Vec<i32> = cases.iter().flat_map(|c| c.keys.iter().copied()).collect();
        let all = keys.len();
        keys.sort_unstable();
        keys.dedup();
        assert!(keys.len() == all, "a key in two places of a switch");
        self.push(Kind::Switch { scrutinee, cases: cases.into(), default }, ty)
    }

    /// `value` thrown, in a place that wants `ty`.
    pub fn throw(&mut self, value: LirId, ty: ErasedType) -> LirId {
        self.push(Kind::Throw(value), ty)
    }

    /// The local `sym` declared with the value of `init`, held as that value.
    pub fn val(&mut self, sym: SymId, init: LirId) -> LirId {
        self.push(Kind::Val { sym, init, cell: None }, ErasedType::V)
    }
}

/// The nodes of the static initialisers of lazy members' handles and of an enum's values, of the
/// accessors of `super` calls, bridges and a value class's forwarders.
impl Body {

    /// The class value of `of`.
    pub fn class_of(&mut self, of: ErasedType) -> LirId {
        self.push(Kind::ClassOf(of), ErasedType::L(Rc::from("java/lang/Class")))
    }

    pub fn store_static(&mut self, owner: &Rc<str>, name: &str, value: LirId) -> LirId {
        self.push(Kind::StaticFieldStore { owner: owner.clone(), name: Rc::from(name), value }, ErasedType::V)
    }

    /// `owner.name = value` as an expression whose value is the one stored (`Kind::StaticFieldSet`).
    pub fn set_static(&mut self, owner: &Rc<str>, name: &str, value: LirId) -> LirId {
        let ty = self.ty(value).clone();
        self.push(Kind::StaticFieldSet { owner: owner.clone(), name: Rc::from(name), value }, ty)
    }

    pub fn static_field(&mut self, owner: &Rc<str>, name: &str, ty: ErasedType) -> LirId {
        self.push(Kind::StaticField { owner: owner.clone(), name: Rc::from(name) }, ty)
    }
}

/// The nodes of the members a back end synthesizes for case classes and value classes:
/// `equals`, `hashCode`, `canEqual` and their tests.
impl Body {
    /// Whether `value` is an instance of `class`.
    pub fn is(&mut self, value: LirId, class: &Rc<str>) -> LirId {
        self.push(Kind::Is { value, class: class.clone() }, ErasedType::Z)
    }

    pub fn not(&mut self, value: LirId) -> LirId {
        self.push(Kind::Not(value), ErasedType::Z)
    }

    /// `value` cast to the class or interface `ty`, which it is tested to be null or an instance of.
    pub fn checked(&mut self, value: LirId, ty: ErasedType) -> LirId {
        self.push(Kind::Cast { value, op: Cast::Checked }, ty)
    }

    /// The temporary `temp` declared with the value of `init`.
    pub fn keep(&mut self, temp: TempId, init: LirId) -> LirId {
        self.push(Kind::Let { temp, init }, ErasedType::V)
    }

    /// The value of the temporary `temp`, of the type `ty` it was declared at.
    pub fn kept(&mut self, temp: TempId, ty: ErasedType) -> LirId {
        self.push(Kind::Temp(temp), ty)
    }

    /// The labelled block `label` around `body`, which leaves no value.
    pub fn labeled(&mut self, label: LabelId, body: LirId) -> LirId {
        self.push(Kind::Labeled { label, body }, ErasedType::V)
    }

    pub fn tail_loop(&mut self, params: Rc<[SymId]>, body: LirId) -> LirId {
        self.push(Kind::TailLoop { params, body }, self.ty(body).clone())
    }

    /// The labelled block `label` left with no value.
    pub fn leave(&mut self, label: LabelId) -> LirId {
        self.push(Kind::Break { label, value: None }, ErasedType::V)
    }
}

// ---- the class-level plan ----

/// Who may name a member: any class, the classes of its package, or its own class alone.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Visibility {
    Public,
    Package,
    Private,
}

/// What a method is beside its name and signature.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct MethodFlags {
    pub visibility: Visibility,
    /// It takes no receiver.
    pub is_static: bool,
    pub is_final: bool,
    /// It has no body.
    pub is_abstract: bool,
    /// No definition of the source is this method.
    pub synthetic: bool,
    /// It answers a signature the class inherits by calling the class's method of another.
    pub bridge: bool,
}

impl MethodFlags {
    /// A public instance method with a body, as a definition of the source is one.
    pub const PUBLIC: MethodFlags = MethodFlags { visibility: Visibility::Public, is_static: false, is_final: false, is_abstract: false, synthetic: false, bridge: false };
    /// A public method a class declares and does not define.
    pub const ABSTRACT: MethodFlags = MethodFlags { is_abstract: true, ..MethodFlags::PUBLIC };
}

/// What a planned method's parameter is given as. Beside the parameters the source declares, a method takes the
/// values lambda lifting and the class-level plan give it (the instance its code runs on, what its code captures, the
/// key of the non-local returns its code throws, the instances and keys a lifted class's code reads); each is a
/// parameter of its role, so that every writer finds it by its position.
#[derive(Debug, Clone, PartialEq)]
pub enum ParamRole {
    /// A parameter as the source declares it, by its symbol; none where a body names it by its position alone
    /// (`Kind::Param`).
    Declared(Option<SymId>),
    /// The instance the code runs on, taken as a parameter by a method that has no receiver: a lifted body that
    /// reads `this`, a trait's `$init$`.
    Instance,
    /// The underlying value of the value class standing for `this` in its extension method.
    Underlying(ClassId),
    /// The key of the non-local returns the code throws: the one of the def it leaves, which a closure is given; in a
    /// local lazy val's accessor and initialiser `holder` is that val, and the key the one travelling with its holder.
    Key { holder: Option<SymId> },
    /// A local the code captures, held as its value, or in its cell where `cell` is the type of what the cell holds.
    Capture { sym: SymId, cell: Option<ErasedType> },
    /// The key that travels with the holder of the local lazy val, captured beside the holder.
    CapturedKey(SymId),
    /// The instance of the class whose code the code was copied from: a lifted class's copy of a local def of that
    /// class's code reads it (`Gen::class_extras`).
    Enclosing(ClassId),
}

/// A parameter of a planned method: the type its callers pass, and what it is given as.
#[derive(Debug, Clone)]
pub struct MethodParam {
    pub ty: ErasedType,
    pub role: ParamRole,
}

impl MethodParam {
    pub fn declared(sym: Option<SymId>, ty: ErasedType) -> MethodParam {
        MethodParam { ty, role: ParamRole::Declared(sym) }
    }
}

/// The role two parameters of one method would share, which no method has: it takes at most one instance (or
/// underlying value) and one key, each local once (declared or captured), and each other hidden value once; a key
/// is not both its own and captured.
pub fn repeated_role(params: &[MethodParam]) -> Option<&ParamRole> {
    use ParamRole::*;
    let local = |r: &ParamRole| match r {
        Declared(Some(s)) | Capture { sym: s, .. } => Some(*s),
        _ => None,
    };
    let key = |r: &ParamRole| match r {
        Key { holder: Some(x) } | CapturedKey(x) => Some(*x),
        _ => None,
    };
    params.iter().enumerate().find_map(|(i, p)| {
        let same = |q: &MethodParam| match (&p.role, &q.role) {
            (Declared(None), _) | (_, Declared(None)) => false,
            (Instance | Underlying(_), Instance | Underlying(_)) | (Key { .. }, Key { .. }) => true,
            (a, b) if local(a).is_some() || local(b).is_some() => local(a) == local(b),
            (a, b) if key(a).is_some() && key(b).is_some() => key(a) == key(b),
            (a, b) => a == b,
        };
        params[i + 1..].iter().any(same).then_some(&p.role)
    })
}

/// A method a class defines, where `MethodRef` is one that code names: its encoded name and
/// its erased signature, the types its callers pass and are answered with.
/// Its fields are its maker's alone (`MethodDef::new`): a method once made is what it was made.
#[derive(Debug, Clone)]
pub struct MethodDef {
    name: Rc<str>,
    params: Vec<MethodParam>,
    ret: ErasedType,
    flags: MethodFlags,
    /// A lifted method's place among the class's lifted methods (`ClassDef::methods`), none for any other.
    place: Option<u32>,
}

impl MethodDef {
    pub fn new(name: Rc<str>, params: Vec<MethodParam>, ret: ErasedType, flags: MethodFlags, place: Option<u32>) -> MethodDef {
        MethodDef { name, params, ret, flags, place }
    }

    pub fn name(&self) -> &Rc<str> {
        &self.name
    }

    pub fn params(&self) -> &[MethodParam] {
        &self.params
    }

    pub fn ret(&self) -> &ErasedType {
        &self.ret
    }

    pub fn flags(&self) -> MethodFlags {
        self.flags
    }

    pub fn place(&self) -> Option<u32> {
        self.place
    }

    /// The types its callers pass.
    pub fn param_types(&self) -> Vec<ErasedType> {
        self.params.iter().map(|p| p.ty.clone()).collect()
    }
}

/// What a field is beside its name and type.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct FieldFlags {
    pub visibility: Visibility,
    /// The class holds it, not each instance.
    pub is_static: bool,
    pub is_final: bool,
    /// A read sees the last write of any thread.
    pub volatile: bool,
    /// No definition of the source is this field.
    pub synthetic: bool,
    /// It holds a value of the enum its class is the companion of.
    pub enum_value: bool,
}

impl FieldFlags {
    /// A private field of an instance, as a val's or a var's is.
    pub const PRIVATE: FieldFlags = FieldFlags { visibility: Visibility::Private, is_static: false, is_final: false, volatile: false, synthetic: false, enum_value: false };
}

/// What a field of a lifted class holds for the copies of local definitions its code makes, beside its captures: the
/// hidden values its methods' parameters of the same roles are given (`ParamRole`), held for its other methods.
#[derive(Debug, Clone, PartialEq)]
pub enum FieldRole {
    /// The instance of the class whose code the copies were made from.
    Enclosing(ClassId),
    /// The key that travels with the holder of the local lazy val.
    CapturedKey(SymId),
}

/// A field a class defines.
#[derive(Debug, Clone)]
pub struct FieldDef {
    pub name: Rc<str>,
    pub ty: ErasedType,
    pub flags: FieldFlags,
    /// What it holds, where it holds a hidden value of the class's code.
    pub role: Option<FieldRole>,
}

/// What kind of class a class is. Every class the back ends write is public.
#[derive(Clone, Copy, PartialEq, Eq, Debug, Default)]
pub struct ClassFlags {
    /// A trait: its methods are implemented by the classes that extend it.
    pub interface: bool,
    pub is_abstract: bool,
    pub is_final: bool,
    /// An enum's class, or the class of a case of it that takes parameters.
    pub is_enum: bool,
}

impl ClassFlags {
    /// A class no other extends.
    pub const FINAL: ClassFlags = ClassFlags { interface: false, is_abstract: false, is_final: true, is_enum: false };
}

/// A class as a writer of a class-based target receives it, apart from its code.
#[derive(Default)]
pub struct ClassDef {
    /// The binary name, `/` between the packages.
    pub name: Rc<str>,
    pub flags: ClassFlags,
    pub superclass: Rc<str>,
    /// Reduced direct traits, then interfaces supplied by the class's kind. The JVM writer restores targeted direct
    /// traits in place and appends other super-call targets among the bases before the module's interface suffix.
    pub interfaces: Vec<Rc<str>>,
    /// The name of the source file it is written from, where it has one.
    pub source: Option<Rc<str>>,
    /// Where its definition stands, the place of a refusal of the class that has no site of its own; none where
    /// the class has no definition to point at.
    pub place: Option<(crate::source::FileId, crate::source::Span)>,
    /// Fields in declaration order, including those added while holding methods. Each lazy member's handle
    /// precedes the fields declared before it.
    pub fields: Vec<FieldDef>,
    /// In the order they are written, the lifted methods excepted (closures, local defs, a local lazy val's
    /// accessor and initialiser, a local def's default getters): they keep the slots lifted methods were written
    /// in, in the order of their places (`MethodDef::place`, `order_lifted`), `LambdaLift`'s and so scalac's.
    pub methods: Vec<MethodDef>,
}

impl ClassDef {
    /// The lifted methods in the order of their places, in the slots lifted methods were written in; every other
    /// method where it was written. Once the class's last method is written. This is the order of the class file's
    /// members alone: the bodies are written, and their constants entered, in the order the class holds them
    /// (`Gen::drain_pending`), which decides the constants that take a one-byte `ldc`; writing them in this order moves
    /// a method near its size limit past it (tests/cases/lifted_order_pool_near_limit.scala).
    pub fn order_lifted(&mut self) {
        let slots: Vec<usize> = (0..self.methods.len()).filter(|&i| self.methods[i].place.is_some()).collect();
        let mut lifted: Vec<MethodDef> = slots.iter().rev().map(|&i| self.methods.remove(i)).collect();
        lifted.sort_by_key(|m| m.place);
        for (&slot, m) in slots.iter().zip(lifted) {
            self.methods.insert(slot, m);
        }
    }

    pub fn has_method_named(&self, name: &str) -> bool {
        self.methods.iter().any(|m| &*m.name == name)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The layout of a node on a 64-bit target: a payload that would widen it goes behind a pointer.
    #[cfg(target_pointer_width = "64")]
    #[test]
    fn a_node_keeps_its_size() {
        let sizes = (std::mem::size_of::<ErasedType>(), std::mem::size_of::<Kind>(), std::mem::size_of::<Node>());
        println!("ErasedType {} Kind {} Node {}", sizes.0, sizes.1, sizes.2);
        assert_eq!(sizes, (24, 64, 104));
    }

    #[test]
    fn underlying_references_have_the_same_erased_signature() {
        use std::collections::hash_map::DefaultHasher;
        let hash = |t: &ErasedType| {
            let mut h = DefaultHasher::new();
            t.hash(&mut h);
            h.finish()
        };
        for name in ["java/lang/Object", "p/Bound"] {
            let plain = ErasedType::L(Rc::from(name));
            let underlying = ErasedType::Underlying(Rc::from(name));
            assert!(!plain.is_vc_mark());
            assert!(underlying.is_vc_mark());
            assert!(!plain.is_vc_object());
            assert_eq!(underlying.is_vc_object(), name == "java/lang/Object");
            assert_eq!(plain, underlying);
            assert_eq!(hash(&plain), hash(&underlying));
            let (mut a, mut b) = (String::new(), String::new());
            plain.desc(&mut a);
            underlying.desc(&mut b);
            assert_eq!(a, b);
            assert_ne!(plain, ErasedType::I);
            assert_ne!(underlying, ErasedType::I);
        }
    }

    /// A method takes each role once: `repeated_role` finds a second instance, key, local or hidden value, and
    /// passes parameters that differ in their roles or are named by their position alone.
    #[test]
    fn a_method_takes_each_role_once() {
        let p = |role: ParamRole| MethodParam { ty: ErasedType::object(), role };
        let (s, t, c) = (SymId(1), SymId(2), ClassId(3));
        let distinct = [p(ParamRole::Instance), p(ParamRole::Key { holder: Some(s) }), p(ParamRole::Capture { sym: t, cell: None }), p(ParamRole::CapturedKey(t)), p(ParamRole::Enclosing(c)), p(ParamRole::Declared(None)), p(ParamRole::Declared(None)), p(ParamRole::Declared(Some(s)))];
        assert_eq!(repeated_role(&distinct), None);
        let planted = [
            [p(ParamRole::Instance), p(ParamRole::Underlying(c))],
            [p(ParamRole::Key { holder: None }), p(ParamRole::Key { holder: Some(s) })],
            [p(ParamRole::Declared(Some(t))), p(ParamRole::Capture { sym: t, cell: None })],
            [p(ParamRole::Capture { sym: s, cell: None }), p(ParamRole::Capture { sym: s, cell: Some(ErasedType::I) })],
            [p(ParamRole::CapturedKey(s)), p(ParamRole::CapturedKey(s))],
            [p(ParamRole::Key { holder: Some(s) }), p(ParamRole::CapturedKey(s))],
            [p(ParamRole::Enclosing(c)), p(ParamRole::Enclosing(c))],
        ];
        for params in &planted {
            assert!(repeated_role(params).is_some(), "{:?} passed", params);
        }
    }

    fn case(body: &mut Body, keys: &[i32]) -> SwitchCase {
        SwitchCase { keys: keys.into(), body: body.push(Kind::Unit, ErasedType::V) }
    }

    /// A switch's keys, one or more a case, stand once: `Body::switch` makes the node of distinct keys and refuses a key in
    /// two cases, a key twice in one case and a case with no key.
    #[test]
    fn a_switch_is_made_of_distinct_keys() {
        let mut body = Body::default();
        let scrutinee = body.push(Kind::Int(0), ErasedType::I);
        let cases = vec![case(&mut body, &[1, 3]), case(&mut body, &[i32::MIN, i32::MAX])];
        let default = body.push(Kind::Unit, ErasedType::V);
        let made = body.switch(scrutinee, cases, default, ErasedType::V);
        assert!(matches!(body.node(made).kind, Kind::Switch { ref cases, .. } if cases.len() == 2));
        assert_eq!(body.operands(made).len(), 4);
        for keys in [&[&[1, 2][..], &[2][..]][..], &[&[5, 5][..]][..], &[&[1][..], &[][..]][..]] {
            let refused = std::panic::catch_unwind(|| {
                let mut body = Body::default();
                let scrutinee = body.push(Kind::Int(0), ErasedType::I);
                let cases = keys.iter().map(|k| case(&mut body, k)).collect();
                let default = body.push(Kind::Unit, ErasedType::V);
                body.switch(scrutinee, cases, default, ErasedType::V);
            });
            assert!(refused.is_err(), "keys {keys:?} made a switch");
        }
    }
}
