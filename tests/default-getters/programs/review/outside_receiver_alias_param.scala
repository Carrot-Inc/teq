def f(x0: Int): Unit = {
  val x = x0
  trait A { def m(a: Int = x): Int = a + 1 }
  class C extends A { override def m(a: Int): Int = a + 2 }
  type R = A
  def call(c: R): Int = c.m(7)
  println(call(new C()))
}
@main def run(): Unit =
  f(10)
