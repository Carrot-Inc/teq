package supernames

trait Root:
  def m(i: Int): Int = i
  def m(s: String): Int = s.length
trait Mix extends Root:
  override def m(i: Int): Int = super.m(i) + 1
  def supernames$Mix$$super$m(s: String): Int
