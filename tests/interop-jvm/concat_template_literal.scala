// scalac 3.8.4 reports "Not found: type jvm". The plain Scala twin is tests/cases/concat_template_literal.scala.

object Main {
  @jvm("ldc middle") def text(): String = "body"
  def join(i: Int): String = "" + i + text() + i
  def main(args: Array[String]): Unit = println(join(3))
}
