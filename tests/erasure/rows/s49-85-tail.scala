// observe js popentail.Main
package popentail
object Main {
  inline def pair[T <: Tuple](x: Any): Int *: T = x.asInstanceOf[Int *: T]
  def take[T <: Tuple](p: Int *: T, later: T): Int = 1
  def test(x: Any): Unit = {
    try println(take(pair(x), Tuple1(0)))
    catch { case _: ClassCastException => println("cast failed") }
    try println(take(pair[Tuple1[Int]](x), Tuple1(0)))
    catch { case _: ClassCastException => println("cast failed") }
  }
  def main(args: Array[String]): Unit = {
    test(Tuple1(0))
    test((1, 0))
  }
}
