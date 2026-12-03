package plant
class JSGlobal(s: String) extends scala.annotation.StaticAnnotation
@JSGlobal("missingAtRuntime") object O { val x = 7 }
object Main { def main(args: Array[String]): Unit = println(O.x) }
