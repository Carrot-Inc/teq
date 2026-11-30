package getteroverloads

import scala.annotation.targetName

class Options:
  @targetName("read$default$1") def alternative(s: String): Int = s.length
  def read(i: Int = 7): Int = i
