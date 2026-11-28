// scalac 3.8.4 reports "Not found: type jvm".
@jvm("$enumValues($0)") def values(): Int = 6

object Probe:
  def main(args: Array[String]): Unit =
    println(Array(1).pop())
    println(values())

// An array pop precedes an enum lookup in the same method.
// With its own annotation class, scalac 3.8.4 rejects the twin: value pop is not a member of Array[Int]
// command: build
// teq: --target jvm --all-mains
// jars: scala-library
// exit: 3
