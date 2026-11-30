package overriddendefault

trait Base[A]:
  def supplied: A
  def read(x: A = supplied): A = x

class Text extends Base[String]:
  def supplied: String = "default"
  override def read(x: String): String = x
