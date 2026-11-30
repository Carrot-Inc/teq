// observe js ps49_44_more.Main
package ps49_44_more
object O { opaque type I = Int }
object Main {
  def cast(x: Any): Array[? <: O.I] = x.asInstanceOf[Array[? <: O.I]]
  def main(args: Array[String]): Unit =
    try { println(cast(Array("wrong")).length) }
    catch { case _: ClassCastException => println("cast failed") }
}
