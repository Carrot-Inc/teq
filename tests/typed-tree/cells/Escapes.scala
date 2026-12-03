// names whose text holds a tab and backslashes, and a Char literal that is a surrogate alone
object Escapes {
  def `a	b`(x: Int): Int = x + 1
  def `c\\d`: Int = `a	b`(1)
  def surrogate: Char = '\uD800'
}
