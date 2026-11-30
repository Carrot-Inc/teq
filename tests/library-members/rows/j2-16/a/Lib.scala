package lazyhelper

import scala.annotation.{static, targetName}

trait Values:
  lazy val count: Long = 5L
object Values:
  @static @targetName("count$") def decoy(s: String): Int = s.length
