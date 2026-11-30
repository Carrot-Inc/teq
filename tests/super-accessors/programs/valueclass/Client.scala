import accessors.valueclass._

class C extends Mid with T

object Main {
  def main(args: Array[String]): Unit = println(new C().f(new V(1)))
}
