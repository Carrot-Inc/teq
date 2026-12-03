package p25
enum E(val n: Int) extends java.lang.Enum[E]:
  case A extends E(21)
  case B extends E(22)
object Main:
  def main(args: Array[String]): Unit = println(E.B.name() + ":" + E.B.ordinal() + ":" + E.B.n)
