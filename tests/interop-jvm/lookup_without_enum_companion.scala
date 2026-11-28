// scalac 3.8.4 reports "Not found: type jvm".
@jvm("$enumValues($0)") def values(): Int = 6

object Probe:
  def main(args: Array[String]): Unit = println(values())

// A parameterless method requests enum values without supplying a companion.
// With its own annotation class, the plain Scala twin prints `6`.
// command: build
// teq: --target jvm --all-mains
// jars: scala-library
// exit: 3
