inline def f(inline x: Any): String = inline x match
 case n: Int if n > 0 => "hit"
 case _ => "miss"
object Main:
 def main(args: Array[String]): Unit = println(f({ println("effect"); 1 }))
