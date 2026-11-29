object Main:
  def a(): Any = { println("a"); 1 }
  def b(): Any = { println("b"); 2L }
  def compare(): Unit =
    println(a() == b())
    println(a() != b())
  def main(args: Array[String]): Unit = compare()
