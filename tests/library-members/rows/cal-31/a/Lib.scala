package overloadeddefaults

import scala.annotation.targetName

class Base:
  @targetName("readText") def read(s: String)(count: Int = s.length): Int = count
  def read(n: Int): Int = n

class Child extends Base:
  @targetName("readText") override def read(s: String)(count: Int): Int = count + 1
