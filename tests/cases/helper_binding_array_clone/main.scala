object Main:
  def copy[A](a: Array[A]): Array[A] = a.clone()

  def main(args: Array[String]): Unit =
    println(copy(Array(7))(0))
