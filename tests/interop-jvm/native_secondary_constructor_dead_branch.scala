import scala.scalajs.js
import scala.scalajs.js.annotation.JSGlobal

@js.native @JSGlobal("Counter") class Counter:
  def this(n: Int) = this()

object Probe:
  def main(args: Array[String]): Unit =
    println(if false then new Counter(1) != null else 1)

// A class with the standard source's JavaScript-type and global-name marks is created with its
// secondary constructor. The expression occurs in the untaken arm of a constant conditional.
// scalac 3.8.4 reports E008: value scalajs is not a member of scala.
// The plain Scala twin with its own annotation classes prints `1`.
// command: build
// teq: --target jvm --all-mains
// jars: scala-library
// exit: 0
