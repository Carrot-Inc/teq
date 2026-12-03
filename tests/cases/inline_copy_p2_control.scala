// jars: inlinecopy-p2
// The green control beside tests/errors/inline_copy_incomplete_class: a client over version 2 of `pa.P`
// (inlinecopy-p2) that defines both `a` and `b` on an anonymous P and reads `b` through P. Only version 2 satisfies
// it: with version 1 in its place `b` is no member of P, so the build is refused, and without the jar nothing builds.
@main def run(): Unit =
  val p: pa.P = new pa.P { def a: Int = 1; def b: Int = 2 }
  println(p.a + p.b)
  println(p.b)
