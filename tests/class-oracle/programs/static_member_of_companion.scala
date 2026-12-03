package p29
class C
object C:
  @annotation.static def f(): Int = 25
object Main:
  def main(args: Array[String]): Unit = println(C.f())
