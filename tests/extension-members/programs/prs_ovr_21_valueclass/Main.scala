class V(val x: Int) extends AnyVal; trait P { def f(x: V): Int = 11 }; class C extends P { override def f(x: V): Int = 22 }
object Main { def main(args: Array[String]): Unit = { println((new C: P).f(new V(0))) } }
