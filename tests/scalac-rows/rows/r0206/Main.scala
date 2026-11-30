object O:
 println("init")
inline def f(inline x: Any): String = inline x match
 case _ => "ok"
object Main:
 def main(args: Array[String]): Unit = println(f(O.asInstanceOf[Any]))
