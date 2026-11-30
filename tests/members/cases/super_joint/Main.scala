trait A { def f: Any = "a" }
trait B { def f: String = "b" }
class C extends A with B { override def f: String = super.f }
@main def run(): Unit = println(new C().f)
