trait Marker:
  def mark: Int
trait A:
  self: Marker =>
  extension (x: Int) def f: Int = x + mark
class B extends A with Marker:
  def mark: Int = 30
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(2))
