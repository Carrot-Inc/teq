package p07
class A(val f: () => Int)
class B(n: Int) extends A(() => n)
object Main:
  def main(args: Array[String]): Unit = println(new B(10).f())
