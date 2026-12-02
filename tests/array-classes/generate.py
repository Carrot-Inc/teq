"""The makers, shapes and consumers of the JVM array-class matrix."""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Shape:
    name: str
    typ: str
    elem: str
    v: str
    family: str
    param: str = ""
    actual: str = ""
    sample: str = ""
    wrap: str = ""


shapes = [
    Shape("IArray[Int]", "IArray[Int]", "Int", "1", "i"),
    Shape("IArray[String]", "IArray[String]", "String", '"one"', "i"),
    Shape("IArray[IArray[Int]]", "IArray[IArray[Int]]", "IArray[Int]", "IArray(3)", "i"),
    Shape("IArray[T], T open at Int", "IArray[T]", "T", "v", "i", "T: ClassTag", "Int", "1"),
    Shape("IArray[T], T <: String", "IArray[T]", "T", "v", "i", "T <: String: ClassTag", "String", '"one"'),
    Shape("Array[? <: Int]", "Array[? <: Int]", "Int", "1", "a"),
    Shape("Array[? <: String]", "Array[? <: String]", "String", '"one"', "a"),
    Shape("Array[? <: Meter]", "Array[? <: Meter]", "Meter", "new Meter(26)", "a"),
    Shape("Array[? <: Int | String]", "Array[? <: Int | String]", "Int", "1", "a"),
    Shape("Array[? <: CharSequence | StringBuilder]", "Array[? <: CharSequence | StringBuilder]", "String", '"one"', "a"),
    Shape("opaque Words", "Tags.Words", "String", '"one"', "i", wrap="Tags.words"),
    Shape("opaque Meters", "Tags.Meters", "Meter", "new Meter(26)", "a", wrap="Tags.meters"),
    Shape("IArray[Meter]", "IArray[Meter]", "Meter", "new Meter(26)", "i"),
    Shape("Array[? <: Atom.Id[Meter]]", "Array[? <: Atom.Id[Meter]]", "Atom.Id[Meter]", "Atom.id(new Meter(26))", "a"),
    Shape("Array[Int] Java overload control", "Array[Int]", "Int", "1", "java"),
    Shape("Array[Object] Java overload control", "Array[Object]", "Object", '"one"', "java"),
    Shape("Explicit class producers", "", "", "", "literal"),
    Shape("Array[Cut.M], M opaque over Meter", "Array[Cut.M]", "Cut.M", "Cut.make(26)", "a"),
]
common = """package arrmap
import scala.reflect.ClassTag
class Meter(val n: Int) extends AnyVal:
  override def toString: String = n.toString
object Tags:
  opaque type Words <: IArray[String] = IArray[String]
  def words(xs: IArray[String]): Words = xs
  opaque type Meters <: Array[? <: Meter] = Array[? <: Meter]
  def meters(xs: Array[? <: Meter]): Meters = xs
class Box[A](val x: A)
object Support:
  def id[A](a: A): A = a
  def make[A: ClassTag](a: A): IArray[A] = IArray(a)
  def alloc[A: ClassTag](a: A): Array[A] =
    val xs = new Array[A](2)
    xs(0) = a
    xs
  def dim[A: ClassTag](a: A): Array[A] =
    val xs = Array.ofDim[A](2)
    xs(0) = a
    xs
  def variable[A: ClassTag](a: A*): IArray[A] = IArray.from(a)
  def show(x: Any): Unit =
    if x == null then println("null")
    else if x.getClass.isArray then println(x.getClass.getName)
    else println(x)
"""


def makers(shape):
    element, value, typ = shape.elem, shape.v, shape.typ
    if shape.family == "java":
        expr = "Array[Int](1, 2)" if element == "Int" else 'Array[Object]("one", "two")'
        return [("concrete Java overload control", expr, typ, "array")]

    second = "2" if element == "Int" else value
    array = f"Array({value}, {second})"
    immutable = f"IArray({value}, {second})"

    def wrap(expr):
        return f"{shape.wrap}({expr})" if shape.wrap else expr

    choices = [
        ("Array.apply ascribed", array),
        ("IArray.apply ascribed", immutable),
        ("IArray.empty", f"IArray.empty[{element}]"),
        ("IArray.fill", f"IArray.fill[{element}](2)({value})"),
        ("IArray.tabulate", f"IArray.tabulate[{element}](2)(_ => {value})"),
        ("IArray.from", f"IArray.from[{element}](List({value}, {value}))"),
        ("IArray.unsafeFromArray", f"IArray.unsafeFromArray({array})"),
        ("new Array[T] with evidence", f"Support.alloc[{element}]({value})"),
        ("Array.ofDim with evidence", f"Support.dim[{element}]({value})"),
        ("make[A: ClassTag]", f"Support.make[{element}]({value})"),
        ("element ClassTag.newArray", f"summon[ClassTag[{element}]].newArray(2)"),
        ("IArray.map", f"{immutable}.map((x: {element}) => x)"),
        ("IArray.toArray", f"{immutable}.toArray"),
        ("IArray.++", f"{immutable} ++ {immutable}"),
        ("IArray.clone", f"{immutable}.clone()"),
        ("varargs", f"Support.variable[{element}]({value}, {value})"),
        ("IArray.newBuilder", f"{{ val b = IArray.newBuilder[{element}]; b += {value}; b.result() }}"),
        ("IArray.concat", f"IArray.concat[{element}]({immutable}, {immutable})"),
        ("IArray.iterate", f"IArray.iterate[{element}]({value}, 2)(x => x)"),
        ("IArray.filter", f"{immutable}.filter(_ => true)"),
        ("IArray.slice", f"{immutable}.slice(0, 1)"),
    ]
    base = wrap(immutable if shape.family == "i" else array)
    arrays = [(name, wrap(expr)) for name, expr in choices]
    arrays.extend([
        ("generic method", f"Support.id[{typ}]({base})"),
        ("generic class field", f"new Box[{typ}]({base}).x"),
        ("pattern-bound", f"(({base}: Any) match {{ case xs: {typ} => xs }})"),
        ("Array[Any] cast", f"Array[Any]({base})(0).asInstanceOf[{typ}]"),
        ("List[Any] cast", f"List[Any]({base}).head.asInstanceOf[{typ}]"),
    ])
    if shape.family == "i":
        for name, expr in [
            ("new Array[T]", f"Support.alloc[{element}]({value})"),
            ("Array.ofDim", f"Support.dim[{element}]({value})"),
            ("element ClassTag.newArray", f"summon[ClassTag[{element}]].newArray(2)"),
        ]:
            arrays.append((name + " via unsafeFromArray", wrap(f"IArray.unsafeFromArray({expr})")))
        arrays.append(("IArray.withFilter.map", wrap(f"{immutable}.withFilter(_ => true).map((x: {element}) => x)")))
    if element == "Int":
        arrays.extend([("IArray.emptyIntIArray", wrap("IArray.emptyIntIArray")), ("IArray.range", wrap("IArray.range(1, 3)"))])
    if typ == "IArray[IArray[Int]]":
        arrays.extend([("IArray.fill two dimensions", "IArray.fill(2, 2)(1)"),
                       ("IArray.tabulate two dimensions", "IArray.tabulate(2, 2)((a, b) => a + b)")])
    if element == "Atom.Id[Meter]":
        arrays.append(("opaque identity over Meter[]", "Atom.pack(Array(new Meter(26)))"))
    if "|" in typ:
        upper = typ[len("Array[? <: "):-1]
        arrays.append(("Array.apply at union", f"Array[{upper}]({value}, {value})"))
    if element == "Cut.M":
        arrays.append(("new Array[E], E opaque outside its scope", f"new Array[{element}](2)"))
    return [(name, expr, typ, "array") for name, expr in arrays] + [
        ("new Array[S]", f"new Array[{typ}](2)", f"Array[{typ}]", "array"),
        ("Array.ofDim[S]", f"Array.ofDim[{typ}](2)", f"Array[{typ}]", "array"),
        ("shape ClassTag.newArray", f"summon[ClassTag[{typ}]].newArray(2)", f"Array[{typ}]", "array"),
        ("shape ClassTag.runtimeClass", f"summon[ClassTag[{typ}]].runtimeClass", "Class[?]", "class"),
        ("explicit classOf", f"classOf[{typ}]", "Class[?]", "class"),
    ]


def consumers(typ, kind):
    if kind == "class":
        return [("represented class", "println(xs.getName)")]
    return [
        ("method parameter", 'println("passed")'),
        ("xs(0)", "Support.show(xs(0))"),
        ("xs.length", "println(xs.length)"),
        ("library length", "println(IArray.length(xs))"),
        ("qualified companion apply", "Support.show(IArray.apply(xs)(0))"),
        ("library apply", "Support.show(xs.apply(0))"),
        ("library head", "Support.show(xs.head)"),
        ("library map", "Support.show(xs.map(_ => 7))"),
        ("type test", f"println((xs: Any).isInstanceOf[{typ}])"),
        ("Arrays.toString", "println(java.util.Arrays.toString(xs))"),
    ]


@dataclass(frozen=True)
class Cell:
    maker_id: str
    use_id: str
    maker: str
    consumer: str
    shape: str
    kind: str


atom = """object Atom:
  opaque type Id[A] = A
  def id[A](x: A): Id[A] = x
  def pack[A](xs: Array[A]): Array[Id[A]] = xs
"""
cut = """object Cut:
  opaque type M = Meter
  def make(n: Int): M = new Meter(n)
"""
imports = "package arrmap\nimport scala.reflect.ClassTag\n"


def literal_makers():
    for i, shape in enumerate(s for s in shapes if s.family in ("a", "i")):
        typ = f"Array[{shape.typ}]"
        for name, expr in [
            ("ClassTag.apply(classOf[S]).newArray",
             f"ClassTag[{shape.typ}](classOf[{shape.typ}]).newArray(2)"),
            ("java.lang.reflect.Array.newInstance",
             f'val raw = java.lang.reflect.Array.newInstance(classOf[{shape.typ}], 2)\n'
             f'    println("allocated=" + raw.getClass.getName)\n    raw.asInstanceOf[{typ}]'),
        ]:
            yield shape, name, expr, typ, "array", f"{i:02d}"


def generate(shape):
    literal = shape.family == "literal"
    sources = {"Common": common + (atom if literal or shape.elem == "Atom.Id[Meter]" else "")
               + (cut if literal or shape.elem == "Cut.M" else "")}
    cells = {}
    entries = literal_makers() if literal else (
        (shape, maker, expr, typ, kind, "0" if typ == shape.typ else "1" if kind == "array" else "2")
        for maker, expr, typ, kind in makers(shape)
    )
    for j, (subject, maker, expr, typ, kind, group) in enumerate(entries):
        param = f"[{subject.param}]" if subject.param else ""
        arg = "v" if param else ""
        value = "v: T" if param else ""
        apply = "[T]" if param else ""
        actual = f"[{subject.actual}]({subject.sample})" if param else "()"
        m = f"M{j:02d}"
        sources[m] = imports + f"object {m}:\n  def make{param}({value}): {typ} =\n    {expr}\n"
        for h, (consumer, action) in enumerate(consumers(typ, kind)):
            if subject.family == "java" and consumer != "Arrays.toString":
                continue
            c = f"C{group}{h:02d}"
            marker = '"class=" + xs.getClass.getName' if kind == "array" else '"represented=" + xs.getName'
            sources[c] = (imports + f"object {c}:\n  def focus{param}(xs: {typ}): Unit =\n"
                          f"    println({marker})\n    {action}\n")
            n = f"P{j:02d}_{h:02d}"
            call = f"{c}.focus{apply}({m}.make{apply}({arg}))"
            space = " " if literal else "\n    "
            sources[n] = (imports + f"object {n}:\n  def program{param}({value}): Unit ={space}{call}\n"
                          f"  def entry(): Unit = program{actual}\n")
            cells[n] = Cell(m, c, maker, consumer, subject.name, kind)
    closed(sources, cells)
    return sources, cells


# The names the generator gives a maker, a consumer and an entry.
PROGRAM = re.compile(r"\b(?:M\d{2}|C\d{3}|P\d{2}_\d{2})\b")


def closed(sources, cells):
    """A shape's batch is one package of objects and classes, each of a name of its own, and an entry's observation
    depends on no program of the batch but its own pieces: every file opens `package arrmap` and declares nothing
    outside it; every top-level definition is an object or a class, a maker's, a consumer's or an entry's named by its
    own file; an entry names no program but its maker and its consumer (its cell's), a maker, a consumer or Common
    none."""
    declared = {}
    for name, text in sources.items():
        first, *lines = text.splitlines()
        if first != "package arrmap" or "_root_" in text or any(line.startswith("package") for line in lines):
            raise ValueError(f"{name}: a generated file declares outside package arrmap")
        for line in lines:
            if not line or line[0].isspace() or line.startswith("import "):
                continue
            kind, _, rest = line.partition(" ")
            top = re.match(r"\w+", rest)
            if kind not in ("object", "class") or not top or (name != "Common" and top[0] != name):
                raise ValueError(f"{name}: a top-level definition that is not the file's own object or class: {line}")
            if top[0] in declared:
                raise ValueError(f"{top[0]} is declared by {declared[top[0]]} and by {name}")
            declared[top[0]] = name
    for name, text in sources.items():
        own = {name, cells[name].maker_id, cells[name].use_id} if name in cells else {name}
        stray = sorted(set(PROGRAM.findall(text)) - own)
        if stray:
            raise ValueError(f"{name} names {', '.join(stray)}, outside its own pieces")
