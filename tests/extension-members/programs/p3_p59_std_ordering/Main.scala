object Main:
  def main(args: Array[String]): Unit =
    import scala.math.Ordering.Implicits.*
    def less[T: Ordering](x: T, y: T): Boolean = x < y
    println(less(3,4))
