// observe split-js pdeep.Main
package pdeep
type Left = Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Int]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]
type Right = Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[Array[String]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]
trait Base { def f(x: Left): Int; def f(x: Right): Int }
class C extends Base {
  override inline def f(x: Left): Int = 1
  override inline def f(x: Right): Int = 2
}
// client
package pdeep
object Main {
  def main(args: Array[String]): Unit = {
    val b: Base = new C
    println(b.f(null.asInstanceOf[Left]))
    println(b.f(null.asInstanceOf[Right]))
  }
}
