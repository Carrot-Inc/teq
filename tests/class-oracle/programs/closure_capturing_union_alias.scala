package p11
trait T
class A extends T
class B extends T
object Main:
  type U = A | B
  def f(x: U): () => U = () => x
  def main(args: Array[String]): Unit = println(f(new A)().isInstanceOf[A])
