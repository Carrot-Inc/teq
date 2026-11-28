// scalac 3.8.4 reports "Not found: type jvm".
@jvm("bad_z") def first(): Int = 1
@jvm("bad_a") def second(): Int = 2
object Probe { def main(args: Array[String]): Unit = println(second()+first()) }

// Reversing the calls keeps the same two diagnostics in lexical order.
// With its own annotation class, the plain Scala twin prints `3`.
// command: build
// teq: --target jvm --all-mains
// jars: scala-library
// exit: 3
