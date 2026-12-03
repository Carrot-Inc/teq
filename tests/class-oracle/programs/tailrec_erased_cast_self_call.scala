package p31
object Main:
  @annotation.tailrec def f[T](n: Int, x: T): T = if n == 0 then x else f[Any](n-1, x).asInstanceOf[T]
  def main(args: Array[String]): Unit = println(f(100000, "ok"))
