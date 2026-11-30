trait S:
  def run(x: Int): Int
def f(x: Int): Int = x
def f(x: String): String = x
@main def probe(): Unit =
  val s: S = f
  println(s.run(1))
