import scala.compiletime.uninitialized
class C:
  var b: Byte = uninitialized
  var s: Short = uninitialized
  var f: Float = uninitialized
@main def run(): Unit =
  val c = new C
  println(c.b)
  println(c.s)
  println(c.f)
