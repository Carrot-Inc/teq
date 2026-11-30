package literalgetter

object Use:
  def read(c: C): String = c.actual
  def number(c: C): Int = c.literal
