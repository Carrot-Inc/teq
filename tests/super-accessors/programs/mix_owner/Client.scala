import accessors.mix._

class C extends Other with Calls

object Main {
  def main(args: Array[String]): Unit = println(new C().read)
}
