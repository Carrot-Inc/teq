import accessors.generic._

class C extends Mid with Calls[String] {
  override def f(a: String): String = "C>" + super.f(a)
}

object Main {
  def main(args: Array[String]): Unit = {
    val c = new C
    println("loaded")
  }
}
