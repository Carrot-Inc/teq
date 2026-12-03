package p53
class P extends PolyFunction:
  def apply[A](x: A): A = x
object Main:
  def main(args: Array[String]): Unit = println(new P().apply(44))
