import accessors.overload._

class C extends T

object Main {
  def main(args: Array[String]): Unit = {
    val c = new C
    println(c.f(1))
    println(c.f("x"))
  }
}
