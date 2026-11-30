import accessors.missing._

abstract class C extends T

object Main {
  def main(args: Array[String]): Unit = {
    println(classOf[C].getName)
  }
}
