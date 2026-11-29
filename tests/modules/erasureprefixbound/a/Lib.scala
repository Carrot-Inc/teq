package erasureprefixbound

trait Box[A]:
  type X <: A

class Lib:
  def read(b: Box[String])(x: b.X): Int = 1
  def read(x: Int): Int = 2
