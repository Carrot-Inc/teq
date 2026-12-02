trait A:
  def pick[T: Ordering](x: T, y: T): T = summon[Ordering[T]].max(x, y)
class B extends A:
  override def pick[T: Ordering](x: T, y: T): T = summon[Ordering[T]].min(x, y)
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.pick(3, 5))
