class jvm(code: String) extends scala.annotation.StaticAnnotation

object Main:
  @jvm("aconst_null instanceof scala/runtime/Arrays pop")
  private def inspect(): Unit = ()

  def main(args: Array[String]): Unit =
    if args.nonEmpty then inspect()
    println(java.lang.reflect.Array.getLength(java.lang.reflect.Array.newInstance(classOf[Int], 2)))
