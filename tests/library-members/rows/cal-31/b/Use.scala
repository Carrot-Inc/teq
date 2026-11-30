package overloadeddefaults

object Use:
  def defaultFirst(c: Child): Int = c.read("foo")() + c.read(2)
  def overloadFirst(c: Child): Int = c.read(2) + c.read("foo")()
