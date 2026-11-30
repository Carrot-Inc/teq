package literaldefault

class Base:
  def f(x: Int = 7): Int = x
  def f$default$1(s: String): Int = s.length
  inline def literal(s: String): Int = f$default$1(s)
  inline def omitted: Int = f()
