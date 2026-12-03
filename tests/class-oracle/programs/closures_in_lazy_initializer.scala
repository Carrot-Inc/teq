package p06
class C:
  lazy val f = { val g = () => 9; () => g() }
object Main:
  def main(args: Array[String]): Unit = println(new C().f())
