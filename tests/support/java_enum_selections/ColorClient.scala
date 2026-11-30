import colors.Color

object ColorClient:
  def at(i: Int): Color = Color.values.apply(i)
  def named(s: String): Color = Color.valueOf(s)
  def red: Color = Color.Red
