// scalac 3.8.4 reports "Not found: type jvm". The plain Scala twin is tests/cases/template_null_comparison.scala.

object Main {
  @jvm("aconst_null") def nil(): AnyRef = "body"
  def returned(): AnyRef = nil()
  def compare(a: AnyRef): Unit = {
    println(a eq nil())
    println(nil() ne a)
  }
  def main(args: Array[String]): Unit = {
    println(returned())
    compare(null)
    compare("s")
  }
}
