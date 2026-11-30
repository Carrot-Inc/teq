package narrow
object Values:
  val b = Make.byte
  val s = Make.short
  val c = Make.char
  type CharX = c.Out
  type ByteOne = b.Out
  type ShortTwo = s.Out
