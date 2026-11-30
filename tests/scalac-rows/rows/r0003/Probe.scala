class H:
  def id[F[X] <: Array[Array[X]]](x: F[Int]): F[Int] = x
object Main:
  def main(args: Array[String]): Unit =
    println(classOf[H].getDeclaredMethods()(0).toString())
