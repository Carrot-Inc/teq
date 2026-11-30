object Main:
  def at[A](a: Array[A]): A = a(0)

  def main(args: Array[String]): Unit =
    println(at(Array(7)))
