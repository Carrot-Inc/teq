package privatesuper

trait Root:
  def f(x: String): String
class Base extends Root:
  def f(x: String): String = x
trait Decoy:
  private def f(x: String): String = x + "?"
  def other(x: String): String = f(x)
trait Mix extends Root:
  abstract override def f(x: String): String = super.f(x) + "!"
