package p13
trait A
trait B
class C extends A, B
object Main:
  def f(x: A & B): () => (A & B) = () => x
  def main(args: Array[String]): Unit = println(f(new C)().isInstanceOf[C])
