inline def f(inline c: Boolean): String = inline if c then "yes" else "no"
object O:
 println("init")
 final val yes = true
object Main:
 def main(args: Array[String]): Unit = println(f(O.yes))
