class jvm(code: String) extends scala.annotation.StaticAnnotation

object Main:
  @jvm("$1:F invokestatic scala/runtime/Statics.floatHash(F)I pop")
  private def inspect(x: Float): Unit = ()

  def main(args: Array[String]): Unit =
    if args.nonEmpty then inspect(1.5f)
    println(7)
