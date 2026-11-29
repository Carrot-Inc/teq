// A field with an alias for a value class type read before and after its initialiser runs.
class V(val i: Int) extends AnyVal {
  override def toString: String = s"V($i)"
}
type Alias = V
class A {
  def read(): Unit = {
    println(later.i)
    println(later.toString)
  }
  read()
  val later: Alias = new V(21)
}
object Main { def main(args: Array[String]): Unit = {
  val a = new A
  a.read()
} }
