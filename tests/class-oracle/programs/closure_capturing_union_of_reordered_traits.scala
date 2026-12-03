package p46
trait Z
trait Y
class A extends Z with Y
class B extends Y with Z
object Main:
  def f(x: A | B): () => (A | B) = () => x
  def main(args: Array[String]): Unit = println(f(new A)().isInstanceOf[Z])
