package receiverowners

class Cell(private val secret: Int):
  inline def own: Int = secret
  inline def peer: Int = Cell.secret(13)
object Cell:
  private def secret(i: Int): Int = i
