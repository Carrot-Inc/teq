object Main:
  implicit class Wrap(val n: Int):
    extension (x: String) def f: Int = n + x.length
  def main(args: Array[String]): Unit =
    val w = new Wrap(10)
    println(w.f("abc"))
