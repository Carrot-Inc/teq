package p52
object Main:
  def f[T <: Int | Double](x: Array[T]): () => Array[T] = () => x
  def main(args: Array[String]): Unit = println(f(Array(1,2))().length)
