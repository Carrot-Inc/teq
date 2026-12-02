trait Ctx { type T }
object Ctx0 extends Ctx { type T = Int }
trait P:
  def f(c: Ctx)(x: c.T): Int = 1
class C extends P:
  override def f(d: Ctx)(x: d.T): Int = 2
object Main:
  def main(args: Array[String]): Unit =
    val b = new C
    val a: P = b
    println(b.f(Ctx0)(0))
    println(a.f(Ctx0)(0))
