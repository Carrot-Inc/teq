object Main:
  def main(args: Array[String]): Unit =
    val k = 2
    trait A:
      extension (x: Int) def f(y: Int = k): Int = x+y
    class B extends A:
      extension (x: Int) override def f(y: Int): Int = x+y
    val a: A = new B
    println(a.f(3)())
