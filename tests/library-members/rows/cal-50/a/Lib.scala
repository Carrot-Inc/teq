package extensionnames

import scala.annotation.targetName

object Ops:
  extension (xs: List[String]) @targetName("textFirst") def first: Int = xs.head.length
  extension (xs: List[Int]) @targetName("intFirst") def first: Int = xs.head
