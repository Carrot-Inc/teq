// scalac 3.8.4 reports "Not found: type jvm".
@jvm("bad_z") def first(): Int = 1
@jvm("bad_a") def second(): Int = 2
object Probe { val a = first(); println(second()); def main(args: Array[String]): Unit = println(a+first()) }

// The module initializer and main both call methods with unsupported instructions.
// With its own annotation class, the plain Scala twin prints `2` then `2`.
// command: build
// teq: --target jvm --all-mains
// jars: scala-library
// exit: 3
