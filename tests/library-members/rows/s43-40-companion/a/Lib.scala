package companionarguments

class Cell:
  private def secret(o: Object): Int = 1
  inline def own(s: String): Int = secret(s)
  inline def peer(s: String): Int = Cell.secret(s)
object Cell:
  private def secret(s: String): Int = 2
