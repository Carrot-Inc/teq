package superbridges

class First extends Base[String]:
  def f(s: String): Int = s.length
class Second extends Swapped[String]:
  def f(s: String): Int = s.length
object Use:
  def call(b: Base[String]): Int = b.f("text") + b.f(1)
