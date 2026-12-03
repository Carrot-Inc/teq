package probe
object O:
  val n: Int = 42
  inline def get: Int = n
object H:
  val key: O.type = null.asInstanceOf[O.type]
