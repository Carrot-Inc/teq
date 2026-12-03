package p12
object Main:
  def f[T](x: Array[T]): () => Array[T] = () => x
  def main(args: Array[String]): Unit = println(f(Array(1,2))().length)
