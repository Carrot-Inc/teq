package p15
class V(val x: Int) extends AnyVal
object Main:
  @annotation.tailrec def f(n: Int, x: V): V = if n == 0 then x else f(n-1, new V(x.x+1))
  def main(args: Array[String]): Unit = println(f(100000, new V(0)).x)
