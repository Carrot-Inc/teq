package p56
class V[A](val x: Array[A]) extends AnyVal
object Main:
  def f(x: V[Int]): () => V[Int] = () => x
  def main(args:Array[String]):Unit = println(f(new V(Array(1,2)))().x.length)
