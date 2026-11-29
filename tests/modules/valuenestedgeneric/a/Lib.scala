package valuenestedgeneric

final class Inner(val n: Int) extends AnyVal
final class Box[A](val value: A) extends AnyVal

object Api:
  def keep(x: Box[Inner]): Box[Inner] = x
