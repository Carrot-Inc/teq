object Main:
  def test[A](x: Any): Boolean = x.isInstanceOf[Array[A @unchecked]]

  def main(args: Array[String]): Unit =
    println(test[Int](Array(7)))
