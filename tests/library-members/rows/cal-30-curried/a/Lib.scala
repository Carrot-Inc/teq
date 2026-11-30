package ctorprior

import scala.annotation.targetName

object C:
  @targetName("$lessinit$greater$default$2")
  def alternative(o: Object): Int = 3
class C(s: String)(val n: Int = s.length)
