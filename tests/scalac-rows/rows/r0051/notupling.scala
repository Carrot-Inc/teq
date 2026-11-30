import scala.language.noAutoTupling
def f(x: (Int, Int)): Int = x._1
@main def test(): Unit = println(f(1, 2))
