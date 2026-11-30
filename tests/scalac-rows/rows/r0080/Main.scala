import scala.compiletime.codeOf
inline def show(inline x: Any): String = codeOf(x)
def multi(x: Int)(y: Int): Int = x + y
@main def run(): Unit =
  val x = 2
  println(show('\n'))
  println(show("é"))
