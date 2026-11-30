package narrowgetter

import scala.annotation.targetName

class Base:
  def entry[A >: String](x: A = "text"): A = x
class Child extends Base:
  @targetName("entry$default$1") def decoy(): AnyRef = new Object
