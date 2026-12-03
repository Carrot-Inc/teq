package p39
object Main:
  def f(x: Int): Int =
    trait T:
      def g = x
    class C extends T
    new C().g
  def main(args: Array[String]): Unit = println(f(35))
