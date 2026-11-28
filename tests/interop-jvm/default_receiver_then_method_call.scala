// scalac 3.8.4 reports "Not found: type js".
trait Reader:
  @js("5") def read(): Int
class Count extends Reader:
  override def read(): Int = 5
def result(r: Reader): Int =
  extension (x: Int = 1) def +:(y: String): String = y + x
  println(+:("b")())
  println(r.read())
  1

object Probe:
  def main(args: Array[String]): Unit = println(result(new Count))

// The local extension's default receiver precedes the call through the trait.
// With its own annotation class, the plain Scala twin prints `b1` then `5` then `1`.
// command: build
// teq: --target jvm --all-mains
// jars: scala-library
// exit: 3
