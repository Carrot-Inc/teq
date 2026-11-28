// scalac 3.8.4 reports "Not found: type jvm".
class Num(val i: Int)
extension (x: Num = new Num(5)) def +:(y: String): String = y + x.i
@main def run(): Unit = {
  println(+: ("b")(new Num(5)))
  println(late())
}
@jvm("bad_late") def fail(): Int = 1
def late(): Int = fail()

// An explicit extension receiver lets the writer reach the later method.
// With its own annotation class, the plain Scala twin prints `b5` then `1`.
// command: build
// teq: --target jvm --all-mains
// jars: scala-library
// exit: 3
