class JSName(val name: String) extends scala.annotation.StaticAnnotation
object Main {
  @JSName("x") def value: Int = 7
  def main(args: Array[String]): Unit = println(value)
}
