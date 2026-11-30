// observe jvm pj3_39_more.Main
package pj3_39_more
object Main {
  def main(args: Array[String]): Unit = {
    println(classOf[Array[Null]].getName)
    println(classOf[Array[Unit]].getName)
    println(classOf[Array[?]].getName)
  }
}
