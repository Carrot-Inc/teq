import accessors.getter_abstract._

class C extends Impl with Mid with Calls

object Main {
  def main(args: Array[String]): Unit = {
    println(new C().f("arg"))
  }
}
