package extensiondefault

import scala.annotation.targetName

final class V(val n: Int) extends AnyVal:
  def f(i: Int = 7): Int = n + i
object V:
  @targetName("f$default$1$extension")
  def other(s: String): Int = s.length
