package defaultparents

trait Root:
  def f(s: String)(n: Int = s.length): Int = n
trait Left extends Root:
  override def f(s: String)(n: Int = 7): Int = n
trait Right extends Root:
  override def f(s: String)(n: Int): Int = n
  def f(i: Int): Int = i
class Mixed extends Left with Right:
  override def f(s: String)(n: Int): Int = n
