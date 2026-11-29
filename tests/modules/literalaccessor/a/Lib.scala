package literalaccessor

final class C:
  private def h(i: Int): Int = i + 1
  def inline$h(s: String): Int = 91
  inline def read(i: Int): Int = h(i)
