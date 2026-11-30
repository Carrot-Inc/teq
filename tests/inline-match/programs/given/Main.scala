import scala.compiletime.*
trait Show[T]:
 def text: String
inline def f[T]: String = inline erasedValue[T] match
 case given Show[t] => summonInline[Show[t]].text
 case _ => "miss"
given Show[Int] with
 def text: String = "show"
object Main:
 def main(args: Array[String]): Unit = println(f[Show[Int]])
