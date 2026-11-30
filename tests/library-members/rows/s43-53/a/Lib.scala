package signedaccessors

class Lib:
  private def choose[F[X] <: Array[Array[X]]](x: Object): Int = 1
  private def choose[F[X] <: Array[Array[X]]](x: F[Int]): Int = 2
  inline def read(x: Array[Array[Int]]): Int =
    choose[[T] =>> Array[Array[T]]](x)
  inline def plain(x: Object): Int =
    choose[[T] =>> Array[Array[T]]](x)
  def both(x: Array[Array[Int]], o: Object): Int =
    choose[[T] =>> Array[Array[T]]](x) + choose[[T] =>> Array[Array[T]]](o)
