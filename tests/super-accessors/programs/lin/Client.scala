trait Base { def f: String = "Base" }
trait L extends Base { override def f: String = "L>" + super.f }
trait R extends Base { override def f: String = "R>" + super.f }
class X extends L with R
class Y extends R with L

object Main {
  def main(args: Array[String]): Unit =
    println(new X().f + " " + new Y().f)
}
