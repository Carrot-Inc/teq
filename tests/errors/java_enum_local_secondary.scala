object Main:
  def main(args: Array[String]): Unit =
    enum Local(val x: Int) extends java.lang.Enum[Local]:
      def this() = this(1)
      case A extends Local(1)
    println(Local.A.name())

// expect: 3:10: error: An enum extending java.lang.Enum must be declared in a static scope
// expect: 1 error found
