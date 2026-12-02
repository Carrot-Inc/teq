trait A:
  extension (x: Int) def f(y: Int, z: Int): Int = x+y+z
class B extends A:
  extension (x: Int) override def f(y: Int, z: Int): Int = x*100+y*10+z
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(3)(z=2,y=4))
