object Main:
  type Nested[X] = Array[Array[X]]
  def main(args: Array[String]): Unit =
    println(new H().pick[Nested](Array(Array(7))))
