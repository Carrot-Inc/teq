// scalac 3.8.4 reports "Not found: type jvm".
@jvm("$0 ineg") def negate(s: String): Int = 3
@jvm("$0:I array_new") def allocate(n: Int): AnyRef = "array"

object Probe:
  def main(args: Array[String]): Unit =
    println(allocate(1))
    println(negate("x"))

// The creation of an array with an unknown element type precedes the negation of a String.
// With its own annotation class, the plain Scala twin prints `array` then `3`.
// command: build
// teq: --target jvm --all-mains
// jars: scala-library
// exit: 3
