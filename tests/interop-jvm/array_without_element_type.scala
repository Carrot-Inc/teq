// scalac 3.8.4 reports "Not found: type jvm".
@jvm("$0:I array_new") def allocate(n: Int): AnyRef = "array"

object Probe:
  def main(args: Array[String]): Unit = println(allocate(1))

// The template creates an array, but the method declares an AnyRef result.
// With its own annotation class, the plain Scala twin prints `array`.
// command: build
// teq: --target jvm --all-mains
// jars: scala-library
// exit: 3
