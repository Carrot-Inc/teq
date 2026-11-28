// scalac 3.8.4 reports "Not found: type jvm".
@jvm("$1:I") def argument(): Int = 2

object Probe:
  def main(args: Array[String]): Unit = println(argument())

// A parameterless method's template reads a second argument.
// With its own annotation class, the plain Scala twin prints `2`.
// command: build
// teq: --target jvm --all-mains
// jars: scala-library
// exit: 3
