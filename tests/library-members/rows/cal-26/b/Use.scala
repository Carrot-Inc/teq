package privateproxies

object Use:
  def read(c: C, x: Int): Int = c.read(x)
  def direct(c: C): Int = c.decoy("text")
