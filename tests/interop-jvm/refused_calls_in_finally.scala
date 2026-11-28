// scalac 3.8.4 reports "Not found: type jvm".
@jvm("bad_z") def first(): Int = 1
@jvm("bad_a") def second(): Int = 2
object Probe { def f(b: Boolean): Int = try { if b then return 3; 4 } finally { println(first()+second()) }; def main(args: Array[String]): Unit = println(f(true)) }

// A return copies the finalizer containing both unsupported instructions.
// With its own annotation class, the plain Scala twin prints `3` then `3`.
// command: build
// teq: --target jvm --all-mains
// jars: scala-library
// exit: 3
