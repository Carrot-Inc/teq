def f(x0: Int): Unit = {
  val x = x0
  trait A { def m(a: Int = x): Int = a + 1 }
  val a = new A { override def m(a: Int): Int = a + 2 }
  println(a.m())
}
@main def run(): Unit =
  f(10)
