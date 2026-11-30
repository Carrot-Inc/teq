import accessors.illegal._

class C extends Wide with Narrow

object Main {
  def main(args: Array[String]): Unit = println(classOf[C].getName)
}
