package probe
trait T { def copy(x: Int): C = new C(9) }
case class C(x: Int) extends T
@main def run(): Unit = println(C(1).copy(2).x)
