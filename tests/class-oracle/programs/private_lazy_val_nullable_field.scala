package p38
class C(private val x: String):
  lazy val f: Int = x.length
object Main:
  def main(args: Array[String]): Unit = println(new C("abc").f)
