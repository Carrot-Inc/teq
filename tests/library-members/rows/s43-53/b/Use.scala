package signedaccessors

object Use:
  def nested(l: Lib, x: Array[Array[Int]]): Int = l.read(x)
  def plain(l: Lib, o: Object): Int = l.plain(o)
