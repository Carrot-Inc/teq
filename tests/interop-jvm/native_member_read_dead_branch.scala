import scala.scalajs.js.Function

def read(c: Function): Int =
  if false then c.length else 1

object Probe:
  def main(args: Array[String]): Unit = println(1)

// scalac 3.8.4 reports E008: value scalajs is not a member of scala.
// The plain Scala twin with its own annotated trait prints `1`.
// command: build
// teq: --target jvm --all-mains
// jars: scala-library
// exit: 0
