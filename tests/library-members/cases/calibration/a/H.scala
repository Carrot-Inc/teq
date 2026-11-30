package calibration

class H:
  def pick(x: Object): String = "objects"
  def pick[F[X] <: Array[Array[X]]](x: F[Int]): String = "nested"
