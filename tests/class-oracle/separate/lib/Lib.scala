package lib
trait T:
  val a: Int = 1
  private var hidden: Int = 2
  lazy val l: Int = 3
  def sum: Int = a + hidden + l
class Box @annotation.publicInBinary private (val n: Int)
object Box:
  inline def make(n: Int): Box = new Box(n)

