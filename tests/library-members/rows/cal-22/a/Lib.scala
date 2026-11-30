package privatevalue

final class W(private val i: Int) extends AnyVal:
  def decoy$$i: Int = i + 1
  def read: Int = i
