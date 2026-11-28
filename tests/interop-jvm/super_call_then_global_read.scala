class JSGlobal(name: String) extends scala.annotation.StaticAnnotation
object js:
  def native: String = "sep"
object Paths:
  @JSGlobal("sep") val separator: String = js.native
// scalac 3.8.4 reports "Not found: type jvm".
trait Parent:
  @jvm("iconst_1") def value(): Int = 1
class Child extends Parent:
  def inherited(): Int =
    println(super.value())
    println(Paths.separator)
    1

object Probe:
  def main(args: Array[String]): Unit = println(new Child().inherited())

// The call of the parent's annotated method precedes the global value selection.
// With its own annotation class, the plain Scala twin prints `1` then `sep` then `1`.
// command: build
// teq: --target jvm --all-mains
// jars: scala-library
// exit: 3
