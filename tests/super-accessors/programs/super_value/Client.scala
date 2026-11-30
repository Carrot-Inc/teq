import accessors.value._

class C extends Value with Calls

object Main {
  def main(args: Array[String]): Unit = println(classOf[C].getName)
}
