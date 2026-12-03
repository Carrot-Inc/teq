package p34
class O(val n: Int):
  def f(x: Int): Int =
    class A:
      class B:
        def g: Int = x + n
      def b = new B
    new A().b.g
object Main:
  def main(args: Array[String]): Unit = println(new O(2).f(3))
