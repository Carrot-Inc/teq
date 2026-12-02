def f(x0: Int): Unit = {
  val x = x0
  trait A { def m(a: Int = x): Int = a + 1 }
  class C extends A { override def m(a: Int): Int = a + 2 }
  val c: A = new C()
  println(c.m(7))
}
@main def run(): Unit =
  f(10)
