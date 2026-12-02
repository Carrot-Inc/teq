import scala.language.experimental.erasedDefinitions; trait P { def f(erased x: Int): Int = 11 }; class C extends P { override def f(erased x: Int): Int = 22 }
object Main { def main(args: Array[String]): Unit = { println((new C: P).f(0)) } }
