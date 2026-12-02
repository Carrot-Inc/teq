def f(x0: Int): Unit = {
  val x = x0
  trait A { def m(a: Int)(b: Int = a + x): Int = b }
  println(new A {}.m(3)())
}
@main def run(): Unit =
  f(10)
