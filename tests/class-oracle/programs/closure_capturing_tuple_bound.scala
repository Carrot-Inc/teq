package p51
object Main:
  type T = Int *: EmptyTuple
  def f[A <: T](x: A): () => A = () => x
  def main(args: Array[String]): Unit = println(f(Tuple1(43))().head)
