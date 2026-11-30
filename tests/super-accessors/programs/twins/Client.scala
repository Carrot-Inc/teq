import accessors.twins._

class Mid extends Base { override def f(x: Int): String = "Mid.int" }
class C extends Mid with Calls

object Main {
  def main(args: Array[String]): Unit = println(new C().both)
}
