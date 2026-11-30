trait Base { def f: String = "Base" }
trait L extends Base { override def f: String = "L>" + super.f }
trait R extends Base { override def f: String = "R>" + super.f }
class Z extends L with R { override def f: String = "Z>" + super[L].f + "|" + super[R].f }

object Main {
  def main(args: Array[String]): Unit =
    println(new Z().f)
}
