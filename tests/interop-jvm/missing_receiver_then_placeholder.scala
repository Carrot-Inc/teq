// scalac 3.8.4 reports "Not found: type jvm".
@jvm("invokevirtual java/lang/String.length()I") def length(): Int = 1
@jvm("$1:I") def argument(): Int = 2

object Probe:
  def main(args: Array[String]): Unit =
    println(length())
    println(argument())

// The invocation with no receiver precedes the read of a missing argument.
// With its own annotation class, the plain Scala twin prints `1` then `2`.
// command: build
// teq: --target jvm --all-mains
// jars: scala-library
// exit: 3
