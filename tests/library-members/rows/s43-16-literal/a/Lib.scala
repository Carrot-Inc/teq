package literalgetter

class C:
  def f(s: String = "default"): String = s
  def f$default$1(): Int = 7
  inline def actual: String = f()
  inline def literal: Int = f$default$1()
