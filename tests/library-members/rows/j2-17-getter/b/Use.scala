package constantgetter

abstract class Deferred extends Values
class Mixed extends Values:
  val current: String = "current"
object Use:
  def from(v: Values): String = v.current
