import scala.annotation.targetName
@targetName("ref") def f(using x: AnyRef): String = "ref"
@targetName("str") def f(using x: String): String = "str"
@main def probe(): Unit = println(f(using "x"))
