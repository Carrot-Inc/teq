def f(x0: Int): Unit = {
  val x = x0
  trait A { def m(a: Int = x): Int = a + 1 }
  class C extends A { def invoke(): Int = super.m() }
  println(new C().invoke())
}
@main def run(): Unit =
  f(10)
