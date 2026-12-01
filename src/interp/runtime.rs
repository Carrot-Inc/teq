//! What the JavaScript runtime provides at run time, over interpreter values: string conversion,
//! cooperative equality and hashing, the members of `Product` by rule, sequence patterns and
//! `getClass`.

use super::value::*;
use super::*;
use crate::symbols::ClassKind;

/// The members of `Product` and `Equals` the rule's product functions read a class's definition of,
/// by the bit `Interp::product_defs` keeps; any other name is asked for at once.
const PRODUCT_DEFS: [(u16, crate::intern::Name); 6] = [
    (1, crate::names::PRODUCT_ITERATOR),
    (2, crate::names::PRODUCT_ARITY),
    (4, crate::names::PRODUCT_ELEMENT),
    (8, crate::names::PRODUCT_PREFIX),
    (16, crate::names::PRODUCT_ELEMENT_NAME),
    (32, crate::names::CAN_EQUAL_METHOD),
];
const PRODUCT_DEFS_KNOWN: u16 = 1 << 15;

fn product_def_bit(name: crate::intern::Name) -> u16 {
    PRODUCT_DEFS.iter().find(|&&(_, n)| n == name).map_or(u16::MAX, |&(bit, _)| bit)
}

impl<'a, 't> Interp<'a, 't> {
    pub(super) fn to_str(&mut self, v: &Value) -> R<String> {
        Ok(match v {
            Value::Unit | Value::Absent => "()".to_string(),
            Value::Null => "null".to_string(),
            Value::Bool(b) => b.to_string(),
            Value::Int(i) => i.to_string(),
            Value::Long(l) => l.to_string(),
            Value::Byte(b) => b.to_string(),
            Value::Short(s) => s.to_string(),
            Value::Char(c) => char_to_string(*c),
            Value::Double(d) => crate::javanum::double_string(*d),
            Value::Float(f) => crate::javanum::float_string(*f),
            Value::Str(s) => s.to_string(),
            Value::Obj(o) => {
                let class = o.class;
                let m = self.member(class, crate::names::TO_STRING);
                let r = self.invoke_member(v.clone(), m, crate::names::TO_STRING, Vec::new())?;
                match r {
                    Value::Str(s) => s.to_string(),
                    Value::Null => "null".to_string(),
                    other => self.to_str(&other)?,
                }
            }
            Value::Fun(_) => "<function>".to_string(),
            Value::Array(a) => {
                let items = a.borrow().clone();
                let mut out = String::from("Array(");
                for (i, item) in items.iter().enumerate() {
                    if i > 0 {
                        out.push_str(", ");
                    }
                    out.push_str(&self.to_str(item)?);
                }
                out.push(')');
                out
            }
            Value::Map(_) => "<map>".to_string(),
            Value::Trie(_) => "<trie>".to_string(),
            Value::Class(c) => crate::interp::value::class_text(&c.qname),
            Value::Match(m) => self.match_group_text(m, 0).unwrap_or_default(),
            Value::Tree(t) => self.show_tree(*t),
            Value::Type(t) => self.show_type_repr(*t),
            Value::Sym(s) => {
                let s = self.live_sym(*s)?;
                self.symbol_name(s)
            }
            Value::Pos(f, s, e) => self.show_position(*f, *s, *e),
            Value::Src(f) => self.typer.source(*f).path.clone(),
        })
    }

    /// `Object.toString`: the class name and the hexadecimal `hashCode`, the class's own where
    /// it defines one.
    pub(super) fn any_to_string(&mut self, v: &Value) -> String {
        match v {
            Value::Obj(o) => {
                let h = self.object_hash(v).unwrap_or_else(|_| self.identity_hash(o));
                format!("{}@{:x}", self.runtime_class_name(o.class), h)
            }
            other => format!("{}@{:x}", self.type_name(other), self.identity_hash_of(other)),
        }
    }

    /// `==`: cooperative equality between numbers and `equals` on objects.
    pub(super) fn equal(&mut self, a: &Value, b: &Value) -> R<bool> {
        if !a.is_number() && a.same(b) {
            return Ok(true);
        }
        self.equals2(a, b)
    }

    fn object_subclass(&mut self, v: &Value, path: &[&str]) -> bool {
        let Value::Obj(o) = v else { return false };
        self.typer.class_at(path).is_some_and(|c| self.is_subclass(o.class, c))
    }

    fn boxed_number(&mut self, v: &Value) -> bool {
        v.is_number() || self.object_subclass(v, &["java", "lang", "Number"])
    }

    fn equals2(&mut self, a: &Value, b: &Value) -> R<bool> {
        if self.boxed_number(a) {
            return self.equals_num_object(a, b);
        }
        if matches!(a, Value::Char(_)) {
            return self.equals_char_object(a, b);
        }
        match (a, b) {
            (Value::Null, _) => Ok(matches!(b, Value::Null)),
            (Value::Obj(_), _) => self.equals_method(a, b),
            // A retained form (teq fix's SemanticDB typing) equals its canonical type.
            (Value::Type(x), Value::Type(y)) => Ok(self.typer.types.same(*x, *y)),
            _ => Ok(false),
        }
    }

    fn equals_num_object(&mut self, a: &Value, b: &Value) -> R<bool> {
        if self.boxed_number(b) {
            self.equals_num_num(a, b)
        } else if matches!(b, Value::Char(_)) {
            self.equals_num_char(a, b)
        } else {
            self.equals_method(a, b)
        }
    }

    fn equals_num_num(&mut self, a: &Value, b: &Value) -> R<bool> {
        if let Some(eq) = a.type_code().max(b.type_code()).compare(a, b) {
            return Ok(eq);
        }
        let scala_number = &["scala", "math", "ScalaNumber"];
        if self.object_subclass(b, scala_number) && !self.object_subclass(a, scala_number) {
            self.equals_method(b, a)
        } else {
            self.equals_method(a, b)
        }
    }

    fn equals_char_object(&mut self, a: &Value, b: &Value) -> R<bool> {
        if matches!(b, Value::Char(_)) {
            Ok(a.same(b))
        } else if self.boxed_number(b) {
            self.equals_num_char(b, a)
        } else {
            self.equals_method(a, b)
        }
    }

    fn equals_num_char(&mut self, a: &Value, b: &Value) -> R<bool> {
        match a.type_code().compare(a, b) {
            Some(eq) => Ok(eq),
            None => self.equals_method(a, b),
        }
    }

    /// `x.equals(y)`, the method rather than `==`: a boxed number equals a box of its own class
    /// and value (a floating point's bits: a NaN equals itself, `-0.0` is not `0.0`), an object
    /// answers by its `equals`, called even on itself; a null receiver throws.
    pub(super) fn equals_method(&mut self, a: &Value, b: &Value) -> R<bool> {
        Ok(match (a, b) {
            (Value::Null, _) => return self.throw_named("NullPointerException", "Cannot invoke \"Object.equals(Object)\" because the value is null"),
            (Value::Int(x), Value::Int(y)) => x == y,
            (Value::Long(x), Value::Long(y)) => x == y,
            (Value::Short(x), Value::Short(y)) => x == y,
            (Value::Byte(x), Value::Byte(y)) => x == y,
            (Value::Char(x), Value::Char(y)) => x == y,
            (Value::Double(x), Value::Double(y)) => x.to_bits() == y.to_bits() || (x.is_nan() && y.is_nan()),
            (Value::Float(x), Value::Float(y)) => x.to_bits() == y.to_bits() || (x.is_nan() && y.is_nan()),
            (x, _) if x.is_number() || matches!(x, Value::Char(_)) => false,
            (Value::Obj(o), _) => {
                let m = self.member(o.class, crate::names::EQUALS);
                matches!(self.invoke_member(a.clone(), m, crate::names::EQUALS, vec![b.clone()])?, Value::Bool(true))
            }
            _ => self.equal(a, b)?,
        })
    }

    /// `##`, and the hash every collection and case class uses for its elements.
    pub(super) fn hash(&mut self, v: &Value) -> R<i32> {
        if let Some(h) = prim_hash(v) {
            return Ok(h);
        }
        self.object_hash(v)
    }

    /// `x.hashCode`, where the boxed classes of the JVM hash their bits.
    pub(super) fn hash_code(&mut self, v: &Value) -> R<i32> {
        if let Some(h) = prim_hash_code(v) {
            return Ok(h);
        }
        self.object_hash(v)
    }

    fn object_hash(&mut self, v: &Value) -> R<i32> {
        match v {
            Value::Obj(o) => {
                let class = o.class;
                let m = self.member(class, crate::names::HASH_CODE);
                match self.invoke_member(v.clone(), m, crate::names::HASH_CODE, Vec::new())? {
                    Value::Int(h) => Ok(h),
                    other => Ok(other.as_i32().unwrap_or(0)),
                }
            }
            Value::Class(c) => Ok(str_hash(&c.qname)),
            other => Ok(self.identity_hash_of(other)),
        }
    }

    // ---- products ----

    /// A case class's `toString` by rule, `ScalaRunTime._toString`: `productIterator.mkString(
    /// productPrefix + "(", ",", ")")`, each read from the fields where the class takes it by
    /// rule too; a case object's or an enum value's is its name.
    pub(super) fn case_to_string(&mut self, v: &Value) -> R<String> {
        let Value::Obj(o) = v else { return self.to_str(v) };
        if let Some(name) = o.name.get() {
            return Ok(name.to_string());
        }
        let Some((fields, display)) = self.case_info(o.class) else { return Ok(self.any_to_string(v)) };
        let info = self.syms().class(o.class);
        if info.kind == ClassKind::Object || info.local_module.is_some() || info.inner_object.is_some() {
            return Ok(display.to_string());
        }
        // A tuple, of no display name, renders as its own `toString` does.
        let mut out = if display.is_empty() { String::new() } else { self.product_prefix(v)? };
        out.push('(');
        let class = o.class;
        let defs = self.product_defs(class);
        if defs & product_def_bit(crate::names::PRODUCT_ITERATOR) != 0 {
            let iterator = self.call_by_name(v.clone(), "productIterator", Vec::new())?;
            let mut first = true;
            while self.call_by_name(iterator.clone(), "hasNext", Vec::new())?.as_bool().unwrap_or(false) {
                let x = self.call_by_name(iterator.clone(), "next", Vec::new())?;
                if !std::mem::replace(&mut first, false) {
                    out.push(',');
                }
                out.push_str(&self.to_str(&x)?);
            }
        } else if defs & (product_def_bit(crate::names::PRODUCT_ARITY) | product_def_bit(crate::names::PRODUCT_ELEMENT)) != 0 {
            let arity = self.product_arity(v)?;
            for i in 0..arity {
                if i > 0 {
                    out.push(',');
                }
                let x = self.product_element(v, i)?;
                out.push_str(&self.to_str(&x)?);
            }
        } else {
            for (i, &key) in fields.iter().enumerate() {
                if i > 0 {
                    out.push(',');
                }
                let field = self.read_slot(v, key);
                out.push_str(&self.to_str(&field)?);
            }
        }
        out.push(')');
        Ok(out)
    }

    /// The definition of `name` an instance of `c` has in the program or a library, which wins
    /// over what the rule gives a product (dotty's `existingDef`): not `Product`'s or `Equals`'s
    /// own, nor a template without a body.
    pub(super) fn defined_member(&mut self, c: ClassId, name: crate::intern::Name) -> Option<Member> {
        if self.product_defs(c) & product_def_bit(name) == 0 {
            return None;
        }
        self.defined_member_now(c, name)
    }

    /// Which of the members `PRODUCT_DEFS` names `c` defines (`defined_member_now`), by bit,
    /// computed once per class: the rule's `toString`, `equals` and `hashCode` ask for them at
    /// every call.
    pub(super) fn product_defs(&mut self, c: ClassId) -> u16 {
        let known = self.product_defs[c.idx()];
        if known != 0 {
            return known;
        }
        let mut bits = PRODUCT_DEFS_KNOWN;
        for (bit, name) in PRODUCT_DEFS {
            if self.defined_member_now(c, name).is_some() {
                bits |= bit;
            }
        }
        self.product_defs[c.idx()] = bits;
        bits
    }

    fn defined_member_now(&mut self, c: ClassId, name: crate::intern::Name) -> Option<Member> {
        let (product, equals) = (self.typer.b.product, self.typer.equals_class());
        match self.member(c, name) {
            Member::Fun(_, k) if Some(k) == product || Some(k) == equals => None,
            m @ (Member::Fun(..) | Member::Constant(_) | Member::Field(_) | Member::Unheld(_) | Member::Lazy(..)) => Some(m),
            _ => None,
        }
    }

    /// `p.canEqual(that)`: the class's definition, else what the rule gives a case class or case
    /// object (`that.isInstanceOf[C]`) and `EnumValue` an enum value (`this eq that`); a product
    /// of no shape compares classes.
    pub(super) fn can_equal(&mut self, p: &Value, that: &Value) -> R<bool> {
        let Value::Obj(o) = p else { return Ok(false) };
        let name = crate::names::CAN_EQUAL_METHOD;
        if let Some(m) = self.defined_member(o.class, name) {
            return Ok(self.invoke_member(p.clone(), m, name, vec![that.clone()])?.as_bool().unwrap_or(false));
        }
        if o.name.get().is_some() {
            return Ok(p.same(that));
        }
        let Value::Obj(t) = that else { return Ok(false) };
        Ok(match self.case_class_of(o.class) {
            Some(c) => self.is_subclass(t.class, c),
            None => o.class == t.class,
        })
    }

    pub(super) fn case_equals(&mut self, a: &Value, b: &Value) -> R<bool> {
        if a.same(b) {
            return Ok(true);
        }
        let (Value::Obj(x), Value::Obj(y)) = (a, b) else { return Ok(false) };
        // A case object equals itself alone: one nested in a class has an instance per
        // enclosing instance, and two of them are not equal.
        if matches!(self.shape_ref(x.class), Shape::CaseObject(_)) {
            return Ok(false);
        }
        // The fields in `SyntheticMembers.equalsBody`'s order, the primitive ones first.
        let Some(fields) = self.case_compared_fields(x.class) else { return Ok(false) };
        // An instance of a subclass may equal one of the case class itself, as under scalac,
        // when the case class defines no equals of its own.
        let related = if x.class == y.class {
            true
        } else {
            let case_class = self.case_class_of(x.class);
            case_class.map_or(false, |c| self.is_subclass(y.class, c) && !self.syms().class(c).subclasses.is_empty())
        };
        if !related {
            return Ok(false);
        }
        // The enclosing instances of a case class nested in a class are one, compared by
        // identity before the fields (`PatternMatcher.addOuterTest` of the rule's `x$0 @ (_: C)`,
        // `TClass::eq_outer`).
        let accessor = self.case_class_of(x.class).and_then(|c| self.tclass_field(c, |tc| tc.eq_outer()).flatten());
        if let Some(accessor) = accessor {
            let name = self.syms().sym(accessor).name;
            let (m, n) = (self.member(x.class, name), self.member(y.class, name));
            let p = self.invoke_member(a.clone(), m, name, Vec::new())?;
            let q = self.invoke_member(b.clone(), n, name, Vec::new())?;
            if !p.same(&q) {
                return Ok(false);
            }
        }
        for &key in fields.iter() {
            let (p, q) = (self.read_slot(a, key), self.read_slot(b, key));
            if !self.equal(&p, &q)? {
                return Ok(false);
            }
        }
        // `SyntheticMembers.equalsBody`: `that.canEqual(this)` after the fields.
        self.can_equal(b, a)
    }

    fn case_class_of(&mut self, c: ClassId) -> Option<ClassId> {
        let mut at = Some(c);
        let mut steps = 0;
        while let Some(k) = at {
            if matches!(self.shape_ref(k), Shape::Case(..) | Shape::CaseObject(_)) {
                return Some(k);
            }
            steps += 1;
            if steps > self.syms().classes.len() {
                break;
            }
            at = self.syms().class(k).superclass;
        }
        None
    }

    /// MurmurHash3's `productHash`; an enum value hashes as its name, a tuple under `TupleN`.
    pub(super) fn case_hash(&mut self, v: &Value) -> R<i32> {
        let Value::Obj(o) = v else { return self.hash(v) };
        if let Some(name) = o.name.get() {
            return Ok(str_hash(name));
        }
        let Some((fields, display)) = self.case_info(o.class) else { return Ok(self.identity_hash(o)) };
        let prefix = if display.is_empty() { format!("Tuple{}", fields.len()) } else { display.to_string() };
        if fields.is_empty() {
            return Ok(str_hash(&prefix));
        }
        let mut h = mix(PRODUCT_SEED, str_hash(&prefix));
        // dotty's `SyntheticMembers.chooseHashcode`: reference fields hash through `productArity`
        // and `productElement` (`MurmurHash3.productHash`), which a class may define.
        let class = o.class;
        let defs = self.product_defs(class);
        let reads_elements = defs & (product_def_bit(crate::names::PRODUCT_ARITY) | product_def_bit(crate::names::PRODUCT_ELEMENT)) != 0;
        if reads_elements && self.case_class_of(class).is_some_and(|c| crate::tir::hashes_through_elements(&self.typer.syms, &self.typer.types, c)) {
            let n = self.product_arity(v)?;
            if n == 0 {
                return Ok(h);
            }
            for i in 0..n {
                let x = self.product_element(v, i)?;
                let k = self.hash(&x)?;
                h = mix(h, k);
            }
            return Ok(finalize_hash(h, n));
        }
        for &key in fields.iter() {
            let field = self.read_slot(v, key);
            let k = self.hash(&field)?;
            h = mix(h, k);
        }
        Ok(finalize_hash(h, fields.len() as i32))
    }

    /// `productArity`: the class's definition, else the case fields' count by rule.
    pub(super) fn product_arity(&mut self, v: &Value) -> R<i32> {
        let Value::Obj(o) = v else { return Ok(0) };
        let name = crate::names::PRODUCT_ARITY;
        if let Some(m) = self.defined_member(o.class, name) {
            return Ok(self.invoke_member(v.clone(), m, name, Vec::new())?.as_i32().unwrap_or(0));
        }
        Ok(self.case_info(o.class).map_or(0, |(fields, _)| fields.len() as i32))
    }

    /// `productElement(i)`: the class's definition, else the case field by rule.
    pub(super) fn product_element(&mut self, v: &Value, i: i32) -> R {
        let Value::Obj(o) = v else { return self.throw_named("IndexOutOfBoundsException", &i.to_string()) };
        let name = crate::names::PRODUCT_ELEMENT;
        if let Some(m) = self.defined_member(o.class, name) {
            return self.invoke_member(v.clone(), m, name, vec![Value::Int(i)]);
        }
        let Some((fields, _)) = self.case_info(o.class) else { return self.throw_named("IndexOutOfBoundsException", &i.to_string()) };
        if i < 0 || i as usize >= fields.len() {
            return self.throw_named("IndexOutOfBoundsException", &i.to_string());
        }
        let x = self.read_slot(v, fields[i as usize]);
        Ok(if let Value::Absent = x { Value::Null } else { x })
    }

    /// A case class's field name, a class's own `productElementName`, or the empty name of any
    /// other product, as the runtime's `$productElementName` answers.
    pub(super) fn product_element_name(&mut self, v: &Value, i: i32) -> R {
        let Value::Obj(o) = v else { return self.throw_named("IndexOutOfBoundsException", &i.to_string()) };
        let name = crate::names::PRODUCT_ELEMENT_NAME;
        if let Some(m) = self.defined_member(o.class, name) {
            return self.invoke_member(v.clone(), m, name, vec![Value::Int(i)]);
        }
        let mut at = Some(o.class);
        let mut steps = 0;
        while let Some(k) = at {
            match self.shape(k) {
                Shape::Case(..) => {
                    let names: Vec<crate::intern::Name> = self.syms().class(k).ctor.first().map(|c| c.params.iter().map(|p| p.name).collect()).unwrap_or_default();
                    if i < 0 || i as usize >= names.len() {
                        return self.throw_named("IndexOutOfBoundsException", &i.to_string());
                    }
                    return Ok(Value::string(self.name(names[i as usize]).to_string()));
                }
                Shape::CaseObject(_) => return self.throw_named("IndexOutOfBoundsException", &i.to_string()),
                _ => {}
            }
            steps += 1;
            if steps > self.syms().classes.len() {
                break;
            }
            at = self.syms().class(k).superclass;
        }
        let name = self.typer.interner.intern("productElementName");
        match self.member(o.class, name) {
            Member::Missing | Member::Builtin(..) => {
                let arity = self.product_arity(v)?;
                if i < 0 || i >= arity {
                    return self.throw_named("IndexOutOfBoundsException", &format!("{} is out of bounds (min 0, max {})", i, arity - 1));
                }
                Ok(Value::string(String::new()))
            }
            m => self.invoke_member(v.clone(), m, name, vec![Value::Int(i)]),
        }
    }

    /// A reflective call by signature (`std/reflect_selectable.scala`): the method of the name of
    /// the receiver's class or its nearest ancestor whose parameters erase to the classes the call
    /// names (`Worker::reflective_sig`), called as the output's reflective proxy calls it, a
    /// value class's argument its underlying value and its result so erased; else the call's
    /// failure, a `NoSuchMethodException`. The classes are the call's literals' where it gives
    /// literals (`Worker::reflective_call_classes`), else the run-time classes' names.
    pub(super) fn call_by_signature(&mut self, args: crate::ast::ListRef, fr: &Rc<Frame>, cx: &Ctx) -> R {
        let list = self.prog().expr_list(args).to_vec();
        let literals = match list.get(2).map(|&e| self.prog().expr(e)) {
            Some(crate::tir::TExpr::SeqLit(items)) => Some(self.prog().expr_list(items).to_vec()),
            _ => None,
        };
        let call = literals.and_then(|l| self.typer.reflective_call_classes(&l, crate::typer::Naming::Jvm));
        let vals = self.eval_list(args, fr, cx)?;
        let [recv, name, classes, call_args, fail] = &vals[..] else { return self.unsupported("a reflective call of other arguments".to_string()) };
        let (recv, fail) = (recv.clone(), fail.clone());
        let name = name.as_str().unwrap_or("").to_string();
        let classes = match call {
            Some(classes) => classes,
            None => self.elements_of(classes)?.iter().map(|c| match c {
                Value::Class(c) => c.qname.to_string(),
                _ => "null".to_string(),
            }).collect(),
        };
        let call_args = match call_args {
            Value::Array(a) => a.borrow().clone(),
            _ => Vec::new(),
        };
        if let Value::Obj(o) = &recv {
            if let Some((m, sig)) = self.signature_member(o.class, &name, &classes) {
                let mut passed = Vec::with_capacity(call_args.len());
                for (b, a) in sig.boxes.iter().zip(call_args) {
                    passed.push(match b {
                        Some(v) => self.construct_new(*v, vec![a], fr)?,
                        None => a,
                    });
                }
                let result = self.invoke(recv, m, passed)?;
                return match sig.unbox {
                    Some(field) => self.get_field(result, field),
                    None => Ok(result),
                };
            }
        }
        let class = match self.class_of_value(&recv) {
            Value::Class(c) => c.qname.to_string(),
            _ => "null".to_string(),
        };
        self.apply_value(fail, vec![Value::string(format!("{}.{}({})", class, name, classes.join(",")))])
    }

    /// The method `name` of the class `class` or the nearest of its ancestors whose parameters erase
    /// to the classes `classes` (`Worker::reflective_sig`), the declaration a reflective call names,
    /// with its signature.
    pub(super) fn signature_member(&mut self, class: ClassId, name: &str, classes: &[String]) -> Option<(SymId, crate::typer::ReflectiveSig)> {
        let n = self.typer.interner.lookup(name)?;
        let bases: Vec<ClassId> = self.syms().class(class).base_types.iter().map(|&(b, _)| b).collect();
        for k in bases {
            let Some(&entry) = self.syms().class(k).members.get(&n) else { continue };
            let alts: Vec<SymId> = match self.syms().alternatives(entry) {
                Some(alts) => alts.to_vec(),
                None => vec![entry],
            };
            for alt in alts {
                // A val is its getter, a method of no parameters.
                match self.typer.reflective_sig(alt, crate::typer::Naming::Jvm) {
                    Some(sig) if sig.classes == classes => return Some((alt, sig)),
                    _ => {}
                }
            }
        }
        None
    }

    /// `productPrefix`: the class's definition, else an enum value's name or the class's.
    pub(super) fn product_prefix(&mut self, v: &Value) -> R<String> {
        let Value::Obj(o) = v else { return Ok(String::new()) };
        let name = crate::names::PRODUCT_PREFIX;
        if let Some(m) = self.defined_member(o.class, name) {
            let prefix = self.invoke_member(v.clone(), m, name, Vec::new())?;
            return self.to_str(&prefix);
        }
        if let Some(name) = o.name.get() {
            return Ok(name.to_string());
        }
        match self.case_info(o.class) {
            Some((fields, display)) if display.is_empty() => Ok(format!("Tuple{}", fields.len())),
            Some((_, display)) => Ok(display.to_string()),
            None => Ok(self.name(self.syms().class(o.class).name).to_string()),
        }
    }

    // ---- sequences ----

    /// The first `n` elements of a sequence, with the rest of it behind them when `rest` is
    /// set; `None` when the sequence is shorter, or longer without `rest`. The rest is dotty's
    /// `PatternMatcher.unapplySeqPlan`'s: the sequence's `toSeq` where the pattern has no element
    /// before it, else its `drop(n)` as that returns it, a library wrapper's conversion its own.
    pub(super) fn seq_pattern(&mut self, v: &Value, n: usize, rest: bool) -> R<Option<Vec<Value>>> {
        if let Value::Array(a) = v {
            let items = a.borrow().clone();
            if if rest { items.len() < n } else { items.len() != n } {
                return Ok(None);
            }
            let mut out: Vec<Value> = items[..n].to_vec();
            if rest {
                out.push(self.array_seq_of(Value::array(items[n..].to_vec()))?);
            }
            return Ok(Some(out));
        }
        if !matches!(v, Value::Obj(_)) {
            return Ok(None);
        }
        let iterator = self.call_by_name(v.clone(), "iterator", Vec::new())?;
        let mut out = Vec::with_capacity(n + 1);
        for _ in 0..n {
            if !self.call_by_name(iterator.clone(), "hasNext", Vec::new())?.as_bool().unwrap_or(false) {
                return Ok(None);
            }
            out.push(self.call_by_name(iterator.clone(), "next", Vec::new())?);
        }
        if rest && n == 0 {
            out.push(self.call_by_name(v.clone(), "toSeq", Vec::new())?);
        } else if rest {
            out.push(self.call_by_name(v.clone(), "drop", vec![Value::Int(n as i32)])?);
        } else if self.call_by_name(iterator, "hasNext", Vec::new())?.as_bool().unwrap_or(false) {
            return Ok(None);
        }
        Ok(Some(out))
    }

    /// Calls the member of the receiver by its source name.
    pub(super) fn call_by_name(&mut self, recv: Value, name: &'static str, args: Vec<Value>) -> R {
        let n = match self.names.get(name) {
            Some(&n) => n,
            None => {
                let n = self.typer.interner.intern(name);
                self.names.insert(name, n);
                n
            }
        };
        match &recv {
            Value::Obj(o) => {
                let class = o.class;
                let m = self.member(class, n);
                self.invoke_member(recv, m, n, args)
            }
            _ => {
                let s = self.find_member_sym(&recv, n);
                match s {
                    Some(s) => self.invoke(recv, s, args),
                    None => {
                        let kind = self.type_name(&recv);
                        self.unsupported(format!("{} has no member {}", kind, name))
                    }
                }
            }
        }
    }

    /// Calls the member of the receiver named at run time, as `Method.invoke` does.
    pub(super) fn call_named(&mut self, recv: Value, name: Name, args: Vec<Value>) -> R {
        match &recv {
            Value::Obj(o) => {
                let class = o.class;
                let m = self.member(class, name);
                self.invoke_member(recv, m, name, args)
            }
            _ => match self.find_member_sym(&recv, name) {
                Some(s) => self.invoke(recv, s, args),
                None => {
                    let kind = self.type_name(&recv);
                    let n = self.name(name).to_string();
                    self.throw_named("NoSuchMethodException", &format!("{}.{}()", kind, n))
                }
            },
        }
    }

    fn find_member_sym(&mut self, v: &Value, name: Name) -> Option<SymId> {
        match v {
            Value::Fun(_) => {
                let pf = self.prog().partial_function?;
                self.syms().class(pf).members.get(&name).copied()
            }
            _ => None,
        }
    }

    /// The elements of an `Array`, a sequence of the standard library or a `Map`, in order.
    pub(super) fn elements_of(&mut self, v: &Value) -> R<Vec<Value>> {
        match v {
            Value::Array(a) => Ok(a.borrow().clone()),
            Value::Obj(_) => {
                if let Some(items) = self.elements_fast(v)? {
                    return Ok(items);
                }
                let iterator = self.call_by_name(v.clone(), "iterator", Vec::new())?;
                let mut out = Vec::new();
                while self.call_by_name(iterator.clone(), "hasNext", Vec::new())?.as_bool().unwrap_or(false) {
                    out.push(self.call_by_name(iterator.clone(), "next", Vec::new())?);
                    if out.len() > 100_000_000 {
                        return self.unsupported("a sequence without an end");
                    }
                }
                Ok(out)
            }
            Value::Null => self.throw_named("NullPointerException", "Cannot iterate over null"),
            other => {
                let kind = self.type_name(other);
                self.unsupported(format!("{} is no sequence", kind))
            }
        }
    }

    // ---- classes ----

    /// `classOf[C]`: the class value named as the JVM names it.
    /// `classOf` of a class, or of an array of `dims` dimensions of it (`TExpr::ClassOf`), named by
    /// its element as the JVM's (`[I`): the interpreter's reflection is what a JVM build's macro
    /// asks scala-library's `Selectable` for (`getMethod(name, paramTypes*)`), where JavaScript's
    /// output has the one array class (`Emitter::emit_class_of`).
    pub(super) fn class_literal(&mut self, c: ClassId, dims: u8) -> Value {
        if dims == 0 {
            return self.class_value_of(c);
        }
        self.array_class_literal(c, dims)
    }

    /// The class literal of an array, which few programs write, apart from the dispatch every
    /// expression runs, where the literal of a class inlines.
    #[cold]
    #[inline(never)]
    fn array_class_literal(&mut self, c: ClassId, dims: u8) -> Value {
        let element: Rc<str> = match crate::emit::class_of_name(self.syms(), self.typer.interner, c) {
            Some(n) => Rc::from(n),
            None => self.runtime_class_name(c),
        };
        self.class_value_named(&crate::emit::array_class_name(&element, dims))
    }

    pub(super) fn class_value_of(&mut self, c: ClassId) -> Value {
        let qname: Rc<str> = match crate::emit::class_of_name(self.syms(), self.typer.interner, c) {
            Some(n) => Rc::from(n),
            None => self.runtime_class_name(c),
        };
        if let Some(v) = self.class_values.get(&qname) {
            return Value::Class(v.clone());
        }
        let v = Rc::new(ClassValue { class: Some(c), qname: qname.clone() });
        self.class_values.insert(qname, v.clone());
        Value::Class(v)
    }

    pub(super) fn class_value_named(&mut self, qname: &str) -> Value {
        if let Some(c) = self.class_values.get(qname) {
            return Value::Class(c.clone());
        }
        let qname: Rc<str> = Rc::from(qname);
        // An array's class, whichever its element, is of the array class.
        let class = qname.starts_with('[').then_some(self.typer.b.array);
        let c = Rc::new(ClassValue { class, qname: qname.clone() });
        self.class_values.insert(qname, c.clone());
        Value::Class(c)
    }

    pub(super) fn class_of_value(&mut self, v: &Value) -> Value {
        let (qname, class): (Rc<str>, Option<ClassId>) = match v {
            Value::Int(_) => (Rc::from("java.lang.Integer"), None),
            Value::Long(_) => (Rc::from("java.lang.Long"), None),
            Value::Double(_) => (Rc::from("java.lang.Double"), None),
            Value::Float(_) => (Rc::from("java.lang.Float"), None),
            Value::Byte(_) => (Rc::from("java.lang.Byte"), None),
            Value::Short(_) => (Rc::from("java.lang.Short"), None),
            Value::Char(_) => (Rc::from("java.lang.Character"), None),
            Value::Bool(_) => (Rc::from("java.lang.Boolean"), None),
            Value::Str(_) => (Rc::from("java.lang.String"), None),
            Value::Unit | Value::Absent => (Rc::from("scala.runtime.BoxedUnit"), None),
            Value::Null => (Rc::from("null"), None),
            Value::Fun(_) => (Rc::from("scala.Function1"), None),
            Value::Array(_) => (Rc::from("java.util.ArrayList"), None),
            Value::Map(_) => (Rc::from("java.util.LinkedHashMap"), None),
            Value::Trie(_) => (Rc::from("scala.TrieNode"), None),
            Value::Class(_) => (Rc::from("java.lang.Class"), None),
            Value::Match(_) => (Rc::from("java.util.regex.MatchResult"), None),
            Value::Tree(_) => (Rc::from("scala.quoted.Expr"), None),
            Value::Type(_) => (Rc::from("scala.quoted.Type"), None),
            Value::Sym(_) => (Rc::from("scala.quoted.Quotes.reflectModule.Symbol"), None),
            Value::Pos(..) => (Rc::from("scala.quoted.Quotes.reflectModule.Position"), None),
            Value::Src(_) => (Rc::from("scala.quoted.Quotes.reflectModule.SourceFile"), None),
            // A builtin's instance (`new Object()`) is named as its `classOf` is.
            Value::Obj(o) => match crate::emit::class_of_name(self.syms(), self.typer.interner, o.class) {
                Some(n) => (Rc::from(n), Some(o.class)),
                None => (self.runtime_class_name(o.class), Some(o.class)),
            },
        };
        if let Some(c) = self.class_values.get(&qname) {
            return Value::Class(c.clone());
        }
        let c = Rc::new(ClassValue { class, qname: qname.clone() });
        self.class_values.insert(qname, c.clone());
        Value::Class(c)
    }

    /// The simple name of a class value, as `getSimpleName` gives it.
    pub(super) fn simple_class_name(qname: &str) -> String {
        let last = qname.rsplit('.').next().unwrap_or(qname);
        let last = last.rsplit('$').filter(|s| !s.is_empty()).next().unwrap_or(last);
        last.to_string()
    }

    pub(super) fn match_group_text(&self, m: &MatchValue, i: usize) -> Option<String> {
        let (a, b) = (*m.groups.get(i)?)?;
        Some(m.slice(a, b).into_owned())
    }

    pub(super) fn match_group(&self, m: &MatchValue, i: usize) -> Value {
        match self.match_group_text(m, i) {
            Some(s) => Value::string(s),
            None => Value::Null,
        }
    }
}
