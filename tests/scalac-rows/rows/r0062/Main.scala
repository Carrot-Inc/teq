package scala.compiletime
object Innocent:
  inline def constValue[T]: Int = 97
@main def probe(): Unit = println(Innocent.constValue[1])
