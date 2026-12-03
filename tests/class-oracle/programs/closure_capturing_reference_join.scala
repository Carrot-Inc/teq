package p54
object Main:
  def f(b: Boolean): () => (String | List[Int]) =
    val x = if b then "s" else List(1)
    () => x
  def main(args: Array[String]): Unit = println(f(true)())
