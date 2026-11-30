package rankeddefaults

object Ops:
  extension (xs: List[String]) def f(x: Int): String = xs.head
  extension (xs: List[Int]) def f(x: Int = 7): Int = x
