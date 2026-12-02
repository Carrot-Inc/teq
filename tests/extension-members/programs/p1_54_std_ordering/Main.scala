class B extends scala.math.Ordering.InfixOrderingOps:
  extension (x: Int) def max(y: Int): Int = 99
object Main:
  def main(args: Array[String]): Unit =
    val a: scala.math.Ordering.InfixOrderingOps = new B
    import a.*
    println("a".max("b"))
