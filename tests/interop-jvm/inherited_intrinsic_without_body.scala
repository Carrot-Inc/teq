// scalac 3.8.4 reports "Not found: type js".
trait Reader:
  @js("5") def read(): Int
class Count extends Reader:
  override def read(): Int = 5
def result(r: Reader): Int = r.read()

object Probe:
  def main(args: Array[String]): Unit = println(result(new Count))

// A trait's abstract method has a JavaScript body, and its implementation returns five.
// With its own annotation class, the plain Scala twin prints `5`.
// command: build
// teq: --target jvm --all-mains
// jars: scala-library
// exit: 3
