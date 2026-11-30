class jvm(code: String) extends scala.annotation.StaticAnnotation

object Main:
  @jvm("getstatic scala/runtime/BoxedUnit.UNIT:Lscala/runtime/BoxedUnit; pop")
  private def inspect(): Unit = ()

  def main(args: Array[String]): Unit =
    if args.nonEmpty then inspect()
    println(classOf[Unit].getName)
