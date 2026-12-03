package p08
object Maker:
  inline def make(inline n: Int): () => Int = () => n
object Main:
  def f = Maker.make(11)
  def main(args: Array[String]): Unit = println(f())
