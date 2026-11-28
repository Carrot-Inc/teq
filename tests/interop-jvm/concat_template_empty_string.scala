// scalac 3.8.4 reports "Not found: type jvm". The plain Scala twin is tests/cases/concat_template_empty_string.scala.

object Main {
  @jvm("ldc \"\"") def empty(): String = "body"
  def join(i: Int): String = "" + i + empty() + i
  def main(args: Array[String]): Unit = println(join(3))
}
