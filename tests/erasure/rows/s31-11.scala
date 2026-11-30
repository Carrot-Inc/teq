// observe js ps31_11.Main
package ps31_11
object Main {
  def main(args: Array[String]): Unit = {
    val x: Any = "a"
    try { x.asInstanceOf[Array[Int]]; () }
    catch { case e: ClassCastException => println(e.getMessage.contains("[I")) }
  }
}
