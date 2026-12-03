package p43
class C(s: => String):
  lazy val x: String = s
object Main:
  def main(args: Array[String]): Unit =
    val c = new C("hello")
    println(c.x)
    val f = classOf[C].getDeclaredField("s")
    f.setAccessible(true)
    println(f.get(c) == null)
