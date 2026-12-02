trait A:
  extension (x: Int) def f: Int = 1
class B extends A:
  extension (x: Int) override def f: Int = x + 20
class Wrap(val a: A):
  export a.f
object Main:
  def main(args: Array[String]): Unit =
    val w = new Wrap(new B)
    import w.*
    println(2.f)
