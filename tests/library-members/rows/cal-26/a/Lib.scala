package privateproxies

import scala.annotation.targetName

class C:
  @targetName("target") private def hidden(x: Int): Int = x
  @targetName("inline$target") def decoy(x: String): Int = x.length
  inline def read(x: Int): Int = hidden(x)
