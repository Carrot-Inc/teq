class V(val n: Int) extends AnyVal
class C:
  extension (x: V) def f: Int = x.n+10
object Main:
  def main(args: Array[String]): Unit =
    println(new C().f(new V(2)))
