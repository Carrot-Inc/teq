package erasurelubbases

trait Left
trait Right
final class A extends Left with Right
final class B extends Right with Left

class Lib:
  def ab(x: A | B): Int = 1
  def ba(x: B | A): Int = 2
