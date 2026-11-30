class jvm(code: String) extends scala.annotation.StaticAnnotation

object Main:
  @jvm("getstatic scala/runtime/jvm$package$.MODULE$:Lscala/runtime/jvm$package$; pop")
  private def inspect(): Unit = ()
  private def hash(x: Any): Int = x.##

  def main(args: Array[String]): Unit =
    if args.nonEmpty then inspect()
    println(hash(scala.runtime.marker))
