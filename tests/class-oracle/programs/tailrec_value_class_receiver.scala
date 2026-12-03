package p32
class V(val x: Int) extends AnyVal:
  @annotation.tailrec final def f(n: Int): Int = if n == 0 then x else new V(x+1).f(n-1)
object Main:
  def main(args: Array[String]): Unit = println(new V(0).f(100000))
