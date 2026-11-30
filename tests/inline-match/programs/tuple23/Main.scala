import scala.compiletime.*
inline def f(inline x: Any): String =
 inline x match
  case (a,_,_,_,_,_,_,_,_,_,_,_,_,_,_,_,_,_,_,_,_,_,_) => a.toString
  case _ => "miss"
object Main:
 def main(args: Array[String]): Unit = println(f((1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23)))
