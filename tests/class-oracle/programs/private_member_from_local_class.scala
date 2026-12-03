package p22
class C(private val n: Int):
  def f(): () => Int =
    def local(): Int = n
    class L:
      def g(): Int = local()
    () => new L().g()
object Main:
  def main(args: Array[String]): Unit = println(new C(20).f()())
