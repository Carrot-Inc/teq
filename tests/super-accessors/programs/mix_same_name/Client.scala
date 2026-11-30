import accessors.same._

class C extends second.M with Calls

object Main {
  def main(args: Array[String]): Unit = println(new C().read)
}
