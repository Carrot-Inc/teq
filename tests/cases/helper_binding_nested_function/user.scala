package other.scala

trait Function1[A, B]:
  def apply(x: A): B

final class C extends Function1[Int, Int]:
  def apply(x: Int): Int = x + 1
