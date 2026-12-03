package p01
class Box(val n: Int):
  def f = () => { val g = () => n; g() }
object Box:
  def f = () => { val g = () => 2; g() }
object Main:
  def main(args: Array[String]): Unit = println(new Box(1).f() + Box.f())
