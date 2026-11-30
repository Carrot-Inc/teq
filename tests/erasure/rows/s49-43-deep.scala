// observe js pdeepcast.Main
package pdeepcast
object O { opaque type Id[A] = A }
object Main {
  type Deep[A] = O.Id[O.Id[O.Id[O.Id[O.Id[O.Id[O.Id[O.Id[O.Id[O.Id[O.Id[O.Id[O.Id[O.Id[O.Id[O.Id[O.Id[O.Id[O.Id[O.Id[O.Id[O.Id[O.Id[O.Id[O.Id[O.Id[O.Id[O.Id[O.Id[O.Id[O.Id[O.Id[O.Id[O.Id[A]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]
  def cast[A](x: Any): Any = x.asInstanceOf[Array[Deep[A]]]
  def test(x: Any): Unit =
    try println(cast[Int](x).asInstanceOf[AnyRef] eq x.asInstanceOf[AnyRef])
    catch { case _: ClassCastException => println("cast failed") }
  def main(args: Array[String]): Unit = {
    test(Array(7))
    test("wrong")
  }
}
