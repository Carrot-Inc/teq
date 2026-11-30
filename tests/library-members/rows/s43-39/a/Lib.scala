package productcallees

class Base:
  private def read(x: Char): Int = x + 1
  private def read(x: Int): Int = x + 2
  inline def call(x: Char): Int = read(x)
class Derived extends Base:
  def read(x: Char): Int = 9
