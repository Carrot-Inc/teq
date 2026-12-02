trait A:
  extension [T: Ordering](x: T) def pick(y: T): T = summon[Ordering[T]].max(x, y)
class B extends A:
  extension [T: Ordering](x: T) override def pick(y: T): T = summon[Ordering[T]].min(x, y)
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.pick(3)(5))
