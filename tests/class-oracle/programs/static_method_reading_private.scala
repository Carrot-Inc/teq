package p47
class C
object C:
  private def hidden: Int = 38
  @annotation.static def f: Int = hidden
object Main:
  def main(args: Array[String]): Unit = println(C.f)
