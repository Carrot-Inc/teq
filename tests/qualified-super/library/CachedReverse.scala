class C extends scala.math.Ordering.CachedReverse[Int] { def compare(a: Int,b: Int): Int = a - b }
object Main { def main(args: Array[String]): Unit = { println(new C().reverse.compare(1,2)) } }
