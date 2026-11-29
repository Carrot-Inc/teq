package erasurenarrowconstant

class Lib:
  final val small = java.lang.Byte.MAX_VALUE
  final val wide = java.lang.Short.MAX_VALUE
  def byte(x: small.type): small.type = x
  def short(x: wide.type): wide.type = x
  def byte(x: Int): Int = -1
  def short(x: Int): Int = -2
