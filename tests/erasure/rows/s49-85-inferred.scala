// observe js ps49_85_inferred.Main
package ps49_85_inferred
object Main {
  def choose[T <: Tuple](v: Int *: T, later: T): Int = 1
  def trial(x: Any): Int = choose(x.asInstanceOf, Tuple1(0))
  def main(args: Array[String]): Unit =
    try println(trial(Tuple1(0)))
    catch { case _: ClassCastException => println("cast failed") }
}
