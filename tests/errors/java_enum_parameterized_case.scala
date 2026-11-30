enum E extends java.lang.Enum[E]:
  case A(x: Int)
object Main:
  def main(args: Array[String]): Unit = println(E.A(1).ordinal)

// expect: 2:8: error: paramerized case is not allowed in an enum that extends java.lang.Enum
// expect: 1 error found
