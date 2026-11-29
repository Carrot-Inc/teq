trait Base extends Any:
  def f(i: Int = 1): Int = i
trait Sub extends Any with Base
class R extends Sub:
  override def f(i: Int): Int = i + 1
class V(val u: Sub) extends AnyVal with Sub
type Refined = V { type Marker = Int }
object Main:
  def read(a: Any): Int =
    val v = a.asInstanceOf[Refined]
    (v: Refined).f()
  def main(args: Array[String]): Unit = println(read(new V(new R)))
