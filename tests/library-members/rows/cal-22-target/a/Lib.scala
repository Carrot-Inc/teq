package renamedvalue

import scala.annotation.targetName
import scala.annotation.meta.getter

final class W(@(targetName @getter)("underlying") val n: Int) extends AnyVal:
  def decoy$$underlying: Int = n + 1
