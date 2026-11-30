case class Point(x: Int) derives CanEqual
enum Color:
  case Blue, Green
trait Text extends Any:
  def text: String = toString
class Meter(val value: Int) extends AnyVal with Text
object Token:
  opaque type Id = Int
  def create: Id = 7
  def inside(id: Id): String = id.toString

class Copy extends Cloneable:
  override def clone(): Copy = super.clone().asInstanceOf[Copy]
  override def finalize(): Unit = println("Copy.finalize")
class Facade:
  val point = Point(3)
  export point.{toString as text}

@main def probe(): Unit =
  println(Point(3).toString)
  println(Point(3) == Point(3))
  println(Color.Blue.toString)
  println(new Meter(7).hashCode())
  println(Token.inside(Token.create))
  println(Token.create.toString)

  println(new Facade().text())
  println(new Copy().clone().isInstanceOf[Copy])
  println(Array(1, 4).clone().length)
