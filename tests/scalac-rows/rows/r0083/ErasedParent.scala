import scala.compiletime.erasedValue
trait T(val x: Int)
class C extends T(erasedValue[Int])
object Main { def main(args: Array[String]): Unit = println(new C().x) }
