object Main:
  def size[A](a: Array[A]): Int = a.length

  def main(args: Array[String]): Unit =
    println(size(Array(1, 2, 3)))
