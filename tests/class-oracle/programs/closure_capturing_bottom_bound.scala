package p57
trait T:
  type A <: Null | Null
  def f(x: A): () => A = () => x
object Main extends T:
  type A = Null
  def main(args:Array[String]):Unit = println(f(null)())
