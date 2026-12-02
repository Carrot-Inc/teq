object Main:
  def main(args: Array[String]): Unit =
    val k = 10
    trait A:
      extension (x: Int) def f: Int = x+k
    class B extends A:
      extension (x: String) def f: Int = 90
    val a: A = new B
    println(a.f(3))
