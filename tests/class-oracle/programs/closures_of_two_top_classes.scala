package p03
class A:
  def f = () => 1
class B:
  def f = () => 2
object Main:
  def main(args: Array[String]): Unit = println(new A().f() + new B().f())
