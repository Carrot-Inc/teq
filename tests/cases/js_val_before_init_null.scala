// A Null field read before and after its initialiser runs.
class A {
  def read: Null = later
  println(read)
  val later: Null = null
}
object Main { def main(args: Array[String]): Unit = {
  val a = new A
  println(a.read)
} }
