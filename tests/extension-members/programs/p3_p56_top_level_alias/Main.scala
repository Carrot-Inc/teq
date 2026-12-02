class Box(val n: Int)
extension (x: Box) def f: Int = x.n+10
type Alias = Box
object Main:
  def main(args: Array[String]): Unit =
    val b: Alias = new Box(3)
    println(b.f)
