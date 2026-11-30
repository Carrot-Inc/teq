trait A { def f: String = "A" }
trait B extends A { override def f: String = "B>" + super.f }
trait C extends B { override def f: String = "C>" + super.f }
class D extends C

object Main {
  def main(args: Array[String]): Unit =
    println(new D().f)
}
