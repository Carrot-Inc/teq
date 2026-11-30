package erasedextensions

object Ops:
  extension (xs: List[String]) def first: Int = xs.head.length
  extension (xs: List[Int]) def first: Int = xs.head
