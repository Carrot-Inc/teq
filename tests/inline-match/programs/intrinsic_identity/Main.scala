package scala.compiletime
object Pretender:
 inline def constValue[T]: String = "user body"
object Main:
 def main(args: Array[String]): Unit = println(Pretender.constValue[1])
