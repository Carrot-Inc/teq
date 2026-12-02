class B extends Numeric.ExtraImplicits:
  extension (x: String) def abs: Int = 99
object Main:
  def main(args: Array[String]): Unit =
    val a: Numeric.ExtraImplicits = new B
    import a.*
    println(a.abs(-3)(using Numeric.IntIsIntegral))
