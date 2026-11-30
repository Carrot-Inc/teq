package passingoverloads

class Cell(private val n: Int):
  private[passingoverloads] def read(i: Int): Int = n + i
  private[passingoverloads] def read(s: String): Int = n + s.length

object Read:
  inline def apply(c: Cell): Int = c.read("x")
