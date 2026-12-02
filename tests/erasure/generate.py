"""Scala type forms in ten JVM positions, beneath zero, one or two arrays."""

positions = "parameter result field constructor lambda override by-name repeated default local".split()
spec = []


def add(form, variant, ty, params="", decl=""):
    spec.append((form, variant, ty, params, decl))


add("parameter", "nested applied upper", "F[Int]", "[F[X] <: Array[Array[X]]]")
add("parameter", "applied identity", "F[Int]", "[F[X] <: X]")
add("parameter", "applied array", "F[Int]", "[F[X] <: Array[X]]")
add("member", "applied", "H#F[Int]", "", "trait H { type F[X] <: Array[X] }")
add("member", "prefix argument", "H[String]#E", "", "trait H[A] { type E <: A }")
for v, b in [("open", ""), ("fixed", " <: String")]:
    add("member", v, "H#E", "", "trait H { type E"+b+" }")
for v, ps in [("open", "T"), ("class", "T <: String"), ("primitive", "T <: Int"), ("another parameter", "U <: String,T <: U"), ("intersection", "T <: A & B"), ("union", "T <: A | B"), ("F-bound", "T <: Comparable[T]")]:
    add("parameter", v, "T", "["+ps+"]", "trait A\ntrait B" if v in ("intersection", "union") else "")
for v, ty, dec in [
    ("applied", "Id[Int]", "type Id[A] = A"), ("compound", "Id[Int]", "type Id[A] = Array[Array[A]]"),
    ("nested", "Two[Int]", "type One[A] = Array[A]\ntype Two[A] = One[One[A]]"),
    ("cyclic bound", "T", "type Layer[A] = Array[A]")]:
    add("alias", v, ty, "[T <: Layer[T]]" if v=="cyclic bound" else "", dec)
for v, ty, dec in [("applied", "O.Id[Int]", "opaque type Id[A] = A"), ("compound", "O.Id[Int]", "opaque type Id[A] = Array[Array[A]]"), ("nested", "O.Two[Int]", "opaque type Id[A] = Array[A]; opaque type Two[A] = Id[Id[A]]"), ("cyclic bound", "T", "opaque type Id[A] = Array[A]")]:
    add("opaque", v, ty, "[T <: O.Id[T]]" if v=="cyclic bound" else "", "object O { "+dec+" }")
for v, ty in [("class trait", "C & A"), ("trait class", "A & C"), ("two traits", "B & A"), ("primitive", "Int & A"), ("value class", "V & A"), ("Java parts", "java.io.Serializable & java.lang.CharSequence"), ("Pure", "A & scala.caps.Pure")]:
    add("intersection", v, ty, "", "class C\ntrait A extends Any\ntrait B\nclass V(val i:Int) extends AnyVal")
for v, t, dec in [
    ("base class", "X | Y", "class B; class X extends B; class Y extends B"),
    ("common trait", "X | Y", "trait B; class X extends B; class Y extends B"),
    ("competing traits", "X | Y", "trait A; trait B; class X extends A with B; class Y extends A with B"),
    ("null", "String | Null", ""), ("primitive", "Int | String", ""), ("singletons", "X.type | Y.type", "object X; object Y"),
    ("nested", "X | (Y | Z)", "trait A; class X extends A; class Y extends A; class Z extends A"),
    ("through alias", "O.Id[X] | Y", "trait A; class X extends A; class Y extends A; object O { opaque type Id[T] = T }"),
    ("reference arrays", "Array[X] | Array[Y]", "trait A; class X extends A; class Y extends A"),
    ("primitive arrays", "Array[Int] | Array[Long]", "")]:
    add("union", v, t, "", dec)
for v, t, dec in [
    ("primitive", "V", "class V(val x:Int) extends AnyVal"), ("reference", "V", "class V(val x:String) extends AnyVal"),
    ("parameter", "V[T]", "class V[A](val x:A) extends AnyVal"), ("generic primitive", "V[Int]", "class V[A](val x:A) extends AnyVal"),
    ("generic array", "V[Int]", "class V[A](val x:Array[A]) extends AnyVal"),
    ("boxed nested", "W[V]", "class V(val x:Int) extends AnyVal; class W[A](val x:A) extends AnyVal"),
    ("direct nested", "W", "class V(val x:Int) extends AnyVal; class W(val x:V) extends AnyVal"),
    ("applied nested field", "V[[X] =>> Array[Array[X]],Int]", "class V[F[_],A](val x:F[A]) extends AnyVal")]:
    add("value class", v, t, "[T]" if v=="parameter" else "", dec)
for n in (1, 2, 22, 23):
    add("tuple", str(n), "Tuple1[Int]" if n==1 else "("+",".join(["Int"]*n)+")")
for v, t, p, d in [
    ("cons singleton tail", "Int *: EmptyTuple.type", "", ""), ("cons alias tail", "Int *: EmptyTuple", "", ""),
    ("cons tuple tail", "Int *: Tuple1[String]", "", ""), ("open", "Int *: T", "[T <: Tuple]", ""),
    ("named", "(a: Int, b: String)", "", ""), ("alias", "Tup", "", "type Tup = (Int,String)"),
    ("opaque", "O.Tup", "", "object O { opaque type Tup = (Int,String) }"),
    ("Tuple99 alias tail", "Int *: scala.Tuple99[Int]", "", "")]:
    add("tuple", v, t, p, d)
for n in (0, 1, 22, 23):
    for kind, arrow in [("function", "=>"), ("context function", "?=>")]:
        t="("+",".join(["Int"]*n)+") "+arrow+" Int"
        if n==0 and kind=="context function": t="scala.ContextFunction0[Int]"
        pre=""
        if kind=="context function" and n>=22:
            pre="\n".join(f"trait Arg{i}" for i in range(n))
            t="("+",".join(f"Arg{i}" for i in range(n))+") "+arrow+" Int"
        add(kind, str(n), t, "", pre)
add("function", "dependent", "(x: H) => x.E", "", "trait H { type E }")
add("function", "erased parameter", "(erased x: Int, y: String) => Int", "", "import scala.language.experimental.erasedDefinitions")
add("context function", "dependent", "(x: H) ?=> x.E", "", "trait H { type E }")
add("context function", "erased parameter", "(erased x: Int, y: String) ?=> Int", "", "import scala.language.experimental.erasedDefinitions")
for v, t, p, b in [("reducible", "Pick[Int]", "", ""), ("irreducible", "Pick[T]", "[T]", ""), ("reference bound", "Pick[T]", "[T]", " <: CharSequence")]:
    add("match", v, t, p, "type Pick[X]"+b+" = X match { case Int => String; case String => String }")
add("class", "nominal", "H", "", "class H")
add("class", "applied", "H[Int]", "", "class H[A]")
add("refined", "type member", "H { type E = String }", "", "trait H { type E }")
add("recursive", "self-dependent member", "H { val b: a.type }", "", "trait H { val a: String; val b: Any }")
add("singleton", "module", "O.type", "", "object O")
add("singleton", "stable value", "O.x.type", "", "object O { val x: String = \"x\" }")
for ty, value in [("Byte", "1"), ("Short", "2"), ("Char", "'x'")]:
    add("constant", ty, "'x'" if ty=="Char" else "O.x.type", "", "" if ty=="Char" else f"object O {{ final val x: {ty} = {value} }}")
for t in ["Any", "AnyVal", "AnyRef", "Matchable", "Nothing", "Null", "Unit", "Singleton"]:
    add("special", t, t)
add("polyfunction", "identity", "[A] => A => A")
add("type lambda", "applied", "([X] =>> Array[X])[Int]")
add("inference", "summon result", "O.x.type", "", "object O { given String = \"x\"; val x = summon[String] }")

add("member", "stable prefix", "O.h.E", "", "trait H[A] { type E <: A }; object O { val h: H[String] = throw new Exception() }")
add("match", "mixed alternatives", "Pick[T]", "[T]", "type Pick[X] = X match { case String => String; case Int => Int }")
add("parameter", "generic VC upper", "T", "[T <: V]", "class V(val x:Int) extends AnyVal")
add("opaque", "value-class component", "O.Id[V]", "", "class V(val x:Int) extends AnyVal; object O { opaque type Id[A] = A }")
add("intersection", "Java parts reversed", "java.lang.CharSequence & java.io.Serializable")
add("union", "String and JDK ancestry", "String | java.lang.StringBuilder")
add("tuple", "open wildcard tail", "Int *: Tuple1[?]")
add("tuple", "pair tail agrees", "Int *: (Tuple1[Int] | Tuple1[String])")
add("tuple", "pair tail disagrees", "Int *: (Tuple1[Int] | Tuple2[Int,Int])")
add("value class", "unchecked component proxy", "V @unchecked", "", "class V(val x:Int) extends AnyVal")
add("refined", "annotated", "String @unchecked")
add("parameter", "application as upper", "T", "[F[X] <: Array[Array[X]], T <: F[Int]]")
add("member", "right intersection member", "R#E", "", "trait A; trait B { type E <: String }; type R = A & B")
add("member", "refinement fixes type", "R#E", "", "trait A { type E }; type R = A { type E = String }")
add("member", "bounded by value class", "H#E", "", "class V(val x:Int) extends AnyVal; trait H { type E <: V }")
add("opaque", "compound union bound", "T", "[T <: O.Id[String]]", "object O { opaque type Id[A] = A | Thread }")
add("intersection", "full-name UTF-16 tie", "𐐀 & 豈", "", "trait 𐐀; trait 豈")
add("intersection", "two value classes", "V & W", "", "class V(val x: Int) extends AnyVal; class W(val x: Long) extends AnyVal")
add("intersection", "primitive tie", "Int & Long")
add("intersection", "array comparator", "Array[Int] & Array[Long]")
add("intersection", "left Pure", "scala.caps.Pure & A", "", "trait A")
add("union", "bottom", "Nothing | String")
add("union", "primitive and value class", "Int | V", "", "class V(val x:Int) extends AnyVal")
add("union", "two distinct value classes", "V | W", "", "class V(val x:Int) extends AnyVal; class W(val x:Int) extends AnyVal")
add("function", "user package scala", "fake.scala.ContextFunction1", "", "package fake.scala { class ContextFunction1 }")
add("polyfunction", "XXL", "[A] => ("+",".join(["A"]*23)+") => Int")
add("special", "Pure", "scala.caps.Pure")
add("special", "Tuple", "Tuple")
add("special", "NonEmptyTuple", "NonEmptyTuple")
add("singleton", "prefixed term result", "O.h.x.type", "", "class H[A](val x:A); object O { val h:H[String] = throw new Exception() }")
add("singleton", "this type", "Stable.Self", "", "object Stable { type Self = this.type }")
for narrow, alias in (("Byte", "ByteOne"), ("Short", "ShortTwo")):
    add("constant", "imported "+narrow+" ConstantType", "narrow.Values."+alias)
add("constant", "imported Char ConstantType", "narrow.Values.CharX")
for side, t in [("left", "scala.caps.Pure & scala.util.control.NoStackTrace"), ("right", "scala.util.control.NoStackTrace & scala.caps.Pure")]:
    add("intersection", side+" Pure against library trait", t)
for n, t in [("inferred reference", "String"), ("inferred bottom", "Nothing"), ("inferred null", "Null")]:
    add("inference", n, "O.s.Out", "", "class Evidence[A] { type Out = A }; object O { given Evidence["+t+"] = new Evidence["+t+"]; def pick[T](using e: Evidence[T]): Evidence[T] = e; val s = pick }")
for primitive in ("Boolean", "Int", "Long", "Float", "Double"):
    add("class", "primitive "+primitive, primitive)
for label, lit in [("Int literal", "17"), ("Long literal", "17L"), ("Float literal", "1.5f"), ("Double literal", "1.5d"), ("Boolean literal", "true"), ("String literal", '"x"')]:
    add("constant", label, lit)
add("union", "nested classes on one prefix", "P.I | P.J", "", "trait Common; class Outer { class I extends Common; class J extends Common }; object P extends Outer")
add("union", "opaque value classes", "O.Left | O.Right", "", "class V(val x:Int) extends AnyVal; class W(val x:Int) extends AnyVal; object O { opaque type Left = V; opaque type Right = W }")
add("union", "common Pure", "X | Y", "", "class X extends scala.caps.Pure; class Y extends scala.caps.Pure")
add("union", "universal with reference ancestor and null", "A | Null", "", "trait A extends Any with Comparable[A]")
add("union", "immutable array operands", "IArray[X] | IArray[Y]", "", "trait A; class X extends A; class Y extends A")
add("union", "abstract match array operand", "M[T] | Array[Y]", "[T]", "trait A; class Y extends A; type M[X] <: Array[A] = X match { case String => Array[A] }")
add("polyfunction", "intersection parent", "P", "", "trait Marker; type P = (PolyFunction & Marker) { def apply(x: Int): Int }")
add("polyfunction", "union parent through bottom bound", "P[T]", "[T <: Null]", "type P[N <: Null] = (PolyFunction | N) { def apply(x: Int): Int }")


def cases():
    """Every program opens the package its cell names and declares only inside it (a packaging of its own nests
    there), so no two programs of a batch share a package: checked over every source this yields."""
    packages = set()
    for i, (form, variant, base, params, declarations) in enumerate(spec):
        for depth in range(3):
            typ = "(" + "Array[" * depth + base + "]" * depth + ")"
            probe = "class Probe" + params
            seed = "throw new Exception()"
            bodies = {
                "parameter": probe + f" {{ def focus(x: {typ}): Int = 1 }}",
                "result": probe + f" {{ def focus(): {typ} = {seed} }}",
                "constructor": probe + f"(x: {typ})",
                "field": probe + f" {{ val focus: {typ} = {seed} }}",
                "lambda": probe + f" {{ def make: ({typ}) => Int = (x: {typ}) => 1 }}",
                "override": ("trait Base[A] { def focus(x: A): Any }\n" + probe
                             + f' extends Base[{typ}] {{ def focus(x: {typ}): String = "value" }}'),
                "by-name": probe + f" {{ def focus(x: => {typ}): Int = 1 }}",
                "repeated": probe + f" {{ def focus(x: {typ}*): Int = 1 }}",
                "default": probe + f" {{ def seed: {typ} = {seed}; def focus(x: {typ} = seed): Int = 1 }}",
                "local": (probe + f" {{ def read[A](x: A): Int = 1; def focus(x: {typ}, choose: Boolean): Int = "
                          + f"{{ var tmp: {typ} = x; if choose then tmp = x; read[{typ}](tmp) }} }}"),
            }
            if variant == "erased parameter":
                bodies["default"] = probe + f" {{ def focus(x: {typ} = {seed}): Int = 1 }}"
            for j, position in enumerate(positions):
                key = f"e{i:03}a{depth}p{j}"
                source = f"package {key}\n{declarations}\n{bodies[position]}\n"
                own_package(key, source, packages)
                yield key, (form, variant, depth, position), source


def own_package(key, source, packages):
    """`source`, the program of the cell `key`, opens the package `key` names, no other program of `packages` has
    opened it, and nothing in it names the root package (a packaging of its own nests in the cell's)."""
    if not source.startswith(f"package {key}\n") or key in packages or not key.isidentifier() or "_root_" in source:
        raise ValueError(f"{key}: a generated program declares outside a package of its own")
    packages.add(key)
