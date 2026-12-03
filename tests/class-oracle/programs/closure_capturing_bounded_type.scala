package p14
trait Bound:
  type T <: java.lang.CharSequence
  def f(x: T): () => T = () => x
object Main:
  object B extends Bound:
    type T = String
  def main(args: Array[String]): Unit = println(B.f("ok")().length)
