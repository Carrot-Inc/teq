package traitconstants

trait Values:
  final val literal = 7
  val computed: Int = java.lang.Integer.bitCount(7)
  def count: Int = java.lang.Integer.bitCount(computed)
