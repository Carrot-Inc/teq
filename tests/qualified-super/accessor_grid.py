#!/usr/bin/env python3
"""Generate library/client pairs and report uncovered parameter types in both readers.

accessor_grid.py DIR writes each pair under DIR/<kind>. The shared sources use
Scala 2.13.18 or 3.8.4 as producer and Scala 3.8.4 as reference client.
--inspect PICKLE_DIR TASTY_DIR --teq BIN lists every reader tag and the
witnesses whose accessor parameters contain it. The directories can be
the outputs of record_accessor_grid.py or combined producer class trees.
"""
from dataclasses import dataclass
from pathlib import Path
import argparse


@dataclass(frozen=True)
class Case:
    name: str
    left: str
    right: str
    certain: str
    declarations: str = ""
    params: str = ""
    args: str = ""
    instances: str = ""
    parent_members: str = ""
    client_members: str = ""
    method_params: str = ""
    method_args: str = ""
    first: str = ""
    second: str = ""
    java_params: tuple = ()


def cases():
    yield Case("class", "A", "B", "A, B")
    yield Case("primitive", "Int", "Long", "I, J")
    yield Case("string", "String", "A", "java.lang.String, A")
    yield Case("unit", "Unit", "A", "scala.runtime.BoxedUnit, A")
    yield Case("any", "Any", "A", "java.lang.Object, A")
    yield Case("anyref", "AnyRef", "A", "java.lang.Object, A")
    yield Case("null", "Null", "Int", "free, I")
    yield Case("nothing", "Nothing", "Int", "free, I")
    yield Case("applied", "List[A]", "Vector[A]", "scala.collection.immutable.List, scala.collection.immutable.Vector")
    yield Case("tuple", "(A, A)", "(A, A, A)", "scala.Tuple2, scala.Tuple3")
    yield Case("function", "A => A", "(A, A) => A", "scala.Function1, scala.Function2")
    yield Case("by_name", "=> A", "B", "free, B", first="new A")
    yield Case("repeated", "A*", "B", "free, B", first="new A, new A")
    yield Case("intersection", "A with Z", "B with Z", "{A, Z}, {B, Z}")
    yield Case("union", "A1 | A2", "B1 | B2", "free, free",
               declarations="class A1 extends A\nclass A2 extends A\nclass B1 extends B\nclass B2 extends B")
    yield Case("singleton", "L.type", "R.type", "free, free", declarations="object L\nobject R", first="L", second="R")
    yield Case("constant", '1', '"a"', "free, free", first="1", second='"a"')
    yield Case("refinement", "A { def n: Int }", "B { def n: Int }", "free, free")
    yield Case("existential", "List[_ <: A]", "Vector[_ <: B]", "scala.collection.immutable.List, scala.collection.immutable.Vector")
    yield Case("value_class", "VI", "VJ", "I, J", declarations=VALUE_CLASSES)
    yield Case("abstract_member", "P", "Q", "A, B", parent_members="type P <: A\n  type Q <: B",
               client_members="type P = A\n  type Q = B")
    yield Case("method_parameter", "P", "Q", "A, B", method_params="[P <: A, Q <: B]", method_args="[A, B]",
               first="new A", second="new B")
    yield Case("higher_kinded", "F[A]", "G[A]", "free, free", params="[F[_] <: A, G[_] <: B]", args="[F, G]",
               instances="[FA, GB]", declarations="class FA[X] extends A\nclass GB[X] extends B")
    yield Case("annotation", "A @mark", "B @mark", "free, free", declarations="class mark extends scala.annotation.StaticAnnotation")
    yield Case("match_type", "M[A]", "N[B]", "free, free",
               declarations="object Types { type M[X] = X match { case A => A }; type N[X] = X match { case B => B } }\nimport Types._")
    yield Case("this_type", "this.type", "A", "free, A", first="this")

    yield Case("java_raw", "java.util.List[_]", "java.util.Map[_, _]", "java.util.List, java.util.Map",
               java_params=("java.util.List", "java.util.Map"))
    yield Case("java_generic_array", "Array[E]", "Array[String]", "java.lang.Object[], java.lang.String[]",
               java_params=("E[]", "String[]"), method_params="[E <: Object]", method_args="[Object]",
               first="new Array[Object](0)", second="new Array[String](0)")
    yield Case("bound_cycle", "P", "Q", "free, free", params="[P <: Q, Q <: P]", args="[P, Q]",
               instances="[Nothing, Nothing]")
    yield Case("unbounded", "P", "A", "java.lang.Object, A", params="[P]", args="[P]", instances="[Any]")
    yield Case("refined_method", "A { def n(x: Int): Int }", "B { def n(x: Int): Int }", "free, free")
    yield Case("refined_implicit_method", "A { def n(implicit x: Int): Int }",
               "B { def n(implicit x: Int): Int }", "free, free")
    bounds = [
        ("class", "A", "B", "A, B", "A[], B[]"),
        ("any", "Any", "A", "java.lang.Object, A", "free, A[]"),
        ("anyref", "AnyRef", "A", "java.lang.Object, A", "java.lang.Object[], A[]"),
        ("anyval", "AnyVal", "A", "free, A", "free, A[]"),
        ("matchable", "Matchable", "A", "free, A", "free, A[]"),
        ("singleton", "Singleton", "A", "free, A", "free, A[]"),
        ("universal", "Universal", "A", "Universal, A", "free, A[]"),
        ("null", "Null", "A", "free, A", "free, A[]"),
        ("nothing", "Nothing", "A", "free, A", "free, A[]"),
        ("primitive", "Int", "Long", "I, J", "free, free"),
        ("value_class", "VI", "VJ", "I, J", "free, free"),
        ("intersection", "A with Z", "B with Z", "{A, Z}, {B, Z}", "free, free"),
    ]
    for label, p, q, direct, array in bounds:
        for is_array in (False, True):
            name = ("array_bound_" if is_array else "bound_") + label
            left, right = ("Array[P]", "Array[Q]") if is_array else ("P", "Q")
            other = q
            if is_array and label in ("primitive", "value_class"):
                other = "A"
                array = "free, A[]"
            yield Case(name, left, right, array if is_array else direct,
                       declarations=VALUE_CLASSES if label == "value_class" else "trait Universal extends Any",
                       params=f"[P <: {p}, Q <: {other}]", args="[P, Q]", instances="[Nothing, Nothing]")
    yield Case("bound_recursive", "P", "Q", "A, B", params="[X <: A, Y <: B, P <: X, Q <: Y]",
               args="[X, Y, P, Q]", instances="[A, B, A, B]")
    yield Case("bound_prefix", "h.P", "h.Q", "free, free",
               declarations="trait Holder[X, Y] { type P <: X; type Q <: Y }",
               parent_members="val h: Holder[A, B]", client_members="val h: Holder[A, B] = null")
    for label, p, q, certain in (
        ("class", "A", "B", "A[], B[]"), ("primitive", "Int", "Long", "I[], J[]"),
        ("string", "String", "A", "java.lang.String[], A[]"), ("applied", "List[A]", "Vector[A]", "free, free"),
        ("value_class", "VI", "VJ", "free, free"), ("abstract_member", "P", "Q", "A[], B[]"),
        ("intersection", "A with Z", "B with Z", "free, free"),
    ):
        yield Case("array_" + label, f"Array[{p}]", f"Array[{q}]", certain,
                   declarations=VALUE_CLASSES if label == "value_class" else "",
                   parent_members="type P <: A\n  type Q <: B" if label == "abstract_member" else "",
                   client_members="type P = A\n  type Q = B" if label == "abstract_member" else "")


VALUE_CLASSES = "class VI(val i: Int) extends AnyVal\nclass VJ(val j: Long) extends AnyVal"


def write_pair(root, case):
    out = root / case.name
    out.mkdir(parents=True, exist_ok=True)
    package = "grid_" + case.name
    left = case.first or f"null.asInstanceOf[{case.left}]"
    right = case.second or f"null.asInstanceOf[{case.right}]"
    parent = f"""trait Parent{case.params} {{
  {case.parent_members}
  def f{case.method_params}(x: {case.left}): String = "left"
  def f{case.method_params}(x: {case.right}): String = "right"
}}"""
    if case.java_params:
        jleft, jright = case.java_params
        params = "<E extends Object> " if case.method_params else ""
        (out / "Parent.java").write_text(f"""package {package};
public class Parent {{
  public {params}String f({jleft} x) {{ return "left"; }}
  public {params}String f({jright} x) {{ return "right"; }}
}}
""")
        parent = ""
    (out / "Library.scala").write_text(f"""package {package}
class A
class B
trait Z
{case.declarations}
{parent}
trait Calls{case.params} extends Parent{case.args} {{
  def both: String = super.f{case.method_args}({left}) + "," + super.f{case.method_args}({right})
}}
""")
    (out / "Client.scala").write_text(f"""import {package}._
class Mixed{case.params} extends Calls{case.args} {{
  {case.client_members}
}}
object Main {{
  def main(args: Array[String]): Unit = println(new Mixed{case.instances}().both)
}}
""")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--inspect", nargs=2, type=Path, metavar=("PICKLE_CLASSES", "TASTY_CLASSES"))
    parser.add_argument("--teq", default="teq")
    args = parser.parse_args()
    rows = list(cases())
    for case in rows:
        write_pair(args.directory, case)
    (args.directory / "positions.tsv").write_text("kind\tleft\tright\tcertain\n" + "".join(
        f"{c.name}\t{c.left}\t{c.right}\t{c.certain}\n" for c in rows))
    print(f"{len(rows)} accessor overload pairs")
    if args.inspect:
        from accessor_grid_tags import audit
        audit(args.teq, *args.inspect)


if __name__ == "__main__":
    main()
