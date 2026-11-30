enum E:
  case A(x: Int)
object Main:
  def main(args: Array[String]): Unit = println(E.A(1).ordinal)
