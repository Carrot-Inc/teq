package getterprior

import scala.annotation.targetName

class C:
  @targetName("read$default$2") def alternative(x: Object): Int = 3
  def read(s: String)(i: Int = s.length): Int = i
