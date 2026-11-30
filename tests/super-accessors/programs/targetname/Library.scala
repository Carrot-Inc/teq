package accessors.targetname

import scala.annotation.targetName

trait Base {
  @targetName("different") def f(x: Int): String = "Base"
}

trait T extends Base {
  @targetName("different") override def f(x: Int): String = "T>" + super.f(x)
}
