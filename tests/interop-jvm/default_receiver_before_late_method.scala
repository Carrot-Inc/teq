// scalac 3.8.4 reports "Not found: type jvm".
class Num(val i: Int)
extension (x: Num = new Num(5)) def +:(y: String): String = y + x.i
@main def run(): Unit = {
  println(+: ("b")())
  println(late())
}
@jvm("bad_late") def fail(): Int = 1
def late(): Int = fail()

// A defaulted right-associative extension receiver precedes a call to a later method.
// With its own annotation class, the plain Scala twin prints `b5` then `1`.
// The JVM writer fails on the receiver, before it reaches the later template, in a program it should
// build. These lines pin that failure until it is fixed.
// command: build
// teq: --target jvm --all-mains
// jars: scala-library
// exit: 3
