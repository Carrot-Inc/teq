package scoped
class A:
  extension (x: Int) private[scoped] def f: Int = x + 10
  def go: Int = 2.f
class B extends A:
  extension (x: Int) override private[scoped] def f: Int = x + 20
object Main:
  def main(args: Array[String]): Unit =
    println((new B).go)
