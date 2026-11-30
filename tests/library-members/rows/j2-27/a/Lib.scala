package traitinitializer

import scala.annotation.targetName

trait Plain:
  @targetName("$init") def other(i: Int): Int = i
trait Real:
  val n: Int = 1
