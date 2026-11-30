import accessors.getter._

class C extends Mid with Calls

object Main {
  def main(args: Array[String]): Unit = {
    println(new C().f("arg"))
  }
}
