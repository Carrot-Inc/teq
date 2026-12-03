package p33
object Main:
  def f = List(List("a","b","c","d"), List("e","f","g","h"))
  def main(args: Array[String]): Unit = println(f.flatten.size)
