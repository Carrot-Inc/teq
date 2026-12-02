trait A:
  extension [T: Ordering](x: T) def f: Int = 10
class B extends A:
  extension [T: Ordering](x: T) override def f: Int = 20
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B; import a.*; println(1.f)
