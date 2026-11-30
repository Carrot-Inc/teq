enum Secondary(val x: Int) extends java.lang.Enum[Secondary]:
  def this() = this(1)
  case A extends Secondary()

object Earlier:
  @scala.annotation.tailrec final def f(n: Int): Int = n

// expect: 6:39: error: TailRec optimisation not applicable, method f contains no recursive calls
// expect: 1 error found
