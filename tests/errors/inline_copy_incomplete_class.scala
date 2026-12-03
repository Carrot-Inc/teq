// A library's inline method (inlinecopy-b, built against version 1 of `pa.P`) makes an anonymous P with `a` alone;
// this run sees version 2 (inlinecopy-p2), whose abstract `b` the copy leaves undefined. dotty's RefChecks runs after
// the inlining over the run's units (Compiler.scala 52, 72; Phases.scala 397-420), so the class copied into this unit
// is checked here: scalac 3.8.4 refuses at the call.
// command: build
// teq: --target jvm
// jars: scala-library inlinecopy-p2 inlinecopy-b
// expect: inline_copy_incomplete_class.scala:9:33: error: object creation impossible, since def b: Int in class P
@main def run(): Unit = println(pb.B.mk.a)
