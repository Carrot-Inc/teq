// scalac 3.8.4 reports "Not found: type jvm".
trait Parent:
  @jvm("iconst_1") def value(): Int = 1
class Child extends Parent:
  def inherited(): Int = super.value()

object Probe:
  def main(args: Array[String]): Unit = println(new Child().inherited())

// A subclass calls the inherited method carrying its own JVM template.
// With its own annotation class, the plain Scala twin prints `1`.
// command: build
// teq: --target jvm --all-mains
// jars: scala-library
// exit: 3
