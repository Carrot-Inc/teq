package resultoverloads

object Ops:
  extension (xs: List[String]) def first: String = xs.head
  extension (xs: List[Int]) def first: Int = xs.head
