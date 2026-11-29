package intersectionabi

trait A
trait B
final class Both extends A with B

object Api:
  def keep(x: A & B): A & B = x
