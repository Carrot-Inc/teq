package valuegenericabi

final class Box[A](val value: A) extends AnyVal

object Api:
  def add(x: Box[Int]): Box[Int] = new Box(x.value + 1)
  def keep[A](x: Box[A]): Box[A] = x
