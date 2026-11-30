package overriddendefault

object Use:
  def selected(t: Text): String = t.read()
  def fromBase(t: Base[String]): String = t.read()
