object Main:
  def main(args: Array[String]): Unit =
    val k = 40
    trait A:
      extension (x: Int) def f: Int = x
    class B extends A:
      extension (x: Int) override def f: Int = x+k
    val a: A = new B
    println(a.f(3))
