package constantgetter

import scala.annotation.targetName

trait Values:
  val current: String
  @targetName("current") def literal: Int = 7
