import scala.annotation.targetName; trait A { @targetName("g") def f(x: Int): Int = 11 }; trait B { def f(x: Int): Int = 22 }; class C extends A with B
object Main { def main(args: Array[String]): Unit = { println((new C: A).f(0)) } }
