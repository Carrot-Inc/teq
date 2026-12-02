object Main:
  def main(args: Array[String]): Unit =
    import scala.math.Numeric.Implicits.*
    def sum[T: Numeric](x: T, y: T): T = x + y
    println(sum(3,2))
