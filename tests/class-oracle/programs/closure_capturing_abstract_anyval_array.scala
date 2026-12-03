package p45
trait B:
  type T <: AnyVal
  def f(x: Array[T]): () => Array[T] = () => x
object C extends B:
  type T = Int
object Main:
  def main(args: Array[String]): Unit = println(C.f(Array(1,2))().length)
