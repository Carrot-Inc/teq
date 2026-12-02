trait A:
  extension (x: Int) def f: Int = 10
trait Tag
class B extends A with Tag:
  extension (x: Int) override def f: Int = 20
object Main:
  def main(args: Array[String]): Unit =
    val a: A & Tag = new B
    println(a.f(3))
