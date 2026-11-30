package calibration

object Use:
  type Nested[X] = Array[Array[X]]
  def select(xs: Nested[Int]): String = new H().pick[Nested](xs)
  def run(): String = select(Array(Array(7)))
