// observe members pnamed_opaque_cut_formal.Main$ f
package pnamed_opaque_cut_formal
class V(val x: Int) extends AnyVal
object O:
  opaque type M = V
  def make(i: Int): M = new V(i)
object Main:
  def f(a: Array[O.M]): Int = a.length
  def main(args: Array[String]): Unit =
    val a = new Array[O.M](1)
    println(f(a))
