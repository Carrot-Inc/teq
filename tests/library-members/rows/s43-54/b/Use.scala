package receiverowners

object Published:
  inline def own(c: Cell): Int = c.own
  inline def peer(c: Cell): Int = c.peer
