package p37
class A(val x: Int)
class B(x: Int) extends A(x):
  def f: Int = x
object Main:
  def main(args: Array[String]): Unit = println(new B(32).f)
