// scalac 3.8.4 reports "Not found: type jvm". The plain Scala twin is tests/cases/template_literal_across_argument.scala.

object Main {
  @jvm("ldc kept $1:I dup pop pop") def keep(i: Int): String = "body"
  def argument(): Int = { println("argument"); 4 }
  def main(args: Array[String]): Unit = println(keep(argument()))
}
