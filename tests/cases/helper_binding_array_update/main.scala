object Main:
  def set[A](a: Array[A], v: A): Unit = a(0) = v

  def main(args: Array[String]): Unit =
    val a = Array(1)
    set(a, 7)
    println(a(0))
