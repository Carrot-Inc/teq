package p30
trait T
class A extends T
class B extends T
object Main:
  def f(a: A | B): () => (A | B) =
    var x: A | B = a
    () => {x = new B; x}
  def main(args: Array[String]): Unit = println(f(new A)().isInstanceOf[B])
