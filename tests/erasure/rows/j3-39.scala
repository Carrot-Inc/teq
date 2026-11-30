// observe jvm pj3_39.Main
package pj3_39
object Main {
  def main(args: Array[String]): Unit = {
    println(classOf[String].getName)
    println(classOf[Array[String]].getName)
    println(classOf[Unit].getName)
  }
}
