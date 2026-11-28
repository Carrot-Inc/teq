case class Entry(value: Any)

object Main:
  def same(a: Any, b: Any): Boolean = a == b

  def main(args: Array[String]): Unit =
    println(Entry(7).equals(Entry(7L)))
    println(same(7, 7L))
