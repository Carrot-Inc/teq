trait U extends Any:
  def tag: String
class R extends U:
  def tag: String = "underlying"
class V(val u: U) extends AnyVal with U:
  def tag: String = "box"
trait F[A]:
  def id(a: A): A
class G extends F[V]:
  def id(v: V): V = v
object Main:
  def main(args: Array[String]): Unit =
    val f: F[V] = new G
    val v = f.id(new V(new R))
    println(v.u.tag)
    println((v: U).tag)
