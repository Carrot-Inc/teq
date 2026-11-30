// observe jvm pcal_45.Main
package pcal_45
object Names { class Int }
object Main {
  def main(args: Array[String]): Unit = {
    println(classOf[Int].getName)
    println(classOf[Array[Int]].getName)
    println(classOf[Unit].getName)
    println(classOf[Names.Int].getName)
  }
}
