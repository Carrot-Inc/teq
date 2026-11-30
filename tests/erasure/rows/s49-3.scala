// observe js ps49_3.Main
package ps49_3
class O { class I }
object Main {
  val o = new O
  def cast(x: Any): o.I = x.asInstanceOf[o.I]
  def main(args: Array[String]): Unit =
    try { cast("wrong"); println("accepted") }
    catch { case _: ClassCastException => println("cast failed") }
}
