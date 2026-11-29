// A final Int constant and a final String constant read on both sides of their definitions.
class A {
  def read(): Unit = {
    println(later)
    println(name)
  }
  read()
  final val later = 5
  final val name = "five"
}
object Main { def main(args: Array[String]): Unit = {
  val a = new A
  a.read()
} }
