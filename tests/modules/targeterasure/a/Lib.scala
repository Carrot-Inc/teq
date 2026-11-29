package targeterasure

import scala.annotation.targetName

object N:
  @targetName("texts") def f(x: List[String]): String = "S"
  def f(x: List[Int]): String = "I"
