class A:
  type T = Int
  def one: T = 1
abstract class B extends A:
  override type T
object Main:
  def main(args: Array[String]): Unit =
    println(new A().one)
