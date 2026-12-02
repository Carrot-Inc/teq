class B extends Ordering.InfixOrderingOps:
  extension (x: String) def min(y: String): String = "wrong"
object Main:
  def main(args: Array[String]): Unit =
    val a: Ordering.InfixOrderingOps = new B
    import a.*
    println(a.min(3)(using Ordering.Int)(5))
