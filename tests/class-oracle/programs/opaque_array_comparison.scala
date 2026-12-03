package p58
opaque type Arr[A] = Array[A]
object Arr:
  def ints: Arr[Int] = Array(1,2)
object Main:
  def f(x: Arr[Int]): () => Arr[Int] = () => x
  def main(args:Array[String]):Unit = println(f(Arr.ints)() != null)
