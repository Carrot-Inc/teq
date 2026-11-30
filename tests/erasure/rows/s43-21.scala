// observe split-js pgrid.Main
package pgrid
trait B { def f(xs: Array[Array[Int]]): Int; def f(xs: Array[Array[String]]): Int }
class C extends B {
  override inline def f(xs: Array[Array[Int]]) = 1
  override inline def f(xs: Array[Array[String]]) = 2
}
// client
package pgrid
object Main {
  def main(args: Array[String]): Unit = {
    val b: B = new C
    println(b.f(Array(Array(0))))
    println(b.f(Array(Array("x"))))
  }
}
