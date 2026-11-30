import accessors.generic._

class C extends Mid with Calls[String]

object Main {
  def main(args: Array[String]): Unit = {
    println(new C().f("x"))
  }
}
