class A:
  extension (x: Int) def f: Int = x + 10
  extension (x: String) def f: Int = x.length + 20
object Main:
  def main(args: Array[String]): Unit =
    val a = new A
    println(a.f(2))
    println(a.f("ab"))
