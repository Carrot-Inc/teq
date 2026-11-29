package passingaccessor

class Cell(private[passingaccessor] val number: Int)

object Read:
  inline def apply(c: Cell): Int = c.number
