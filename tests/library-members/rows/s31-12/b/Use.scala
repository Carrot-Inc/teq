package defaultparents

object Use:
  def left(x: Left): Int = x.f("x")()
  def mixed(x: Mixed): Int = x.f(1) + x.f("abc")()
  def reversed(x: Mixed): Int = x.f("abc")() + x.f(1)
