package constructordefault

import scala.annotation.targetName

class C(val x: Int = 7)
object C:
  @targetName("$lessinit$greater$default$1")
  def other(s: String): Int = s.length
