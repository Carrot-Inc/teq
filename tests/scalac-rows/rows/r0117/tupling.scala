import scala.annotation.targetName
@targetName("ints") def f(x: (Int, Int)): String = "int"
@targetName("strings") def f(x: (String, String)): String = "string"
@main def probe(): Unit = println(f(1, 2))
