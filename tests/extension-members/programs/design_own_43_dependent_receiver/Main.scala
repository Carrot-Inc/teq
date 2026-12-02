trait Box:
  type T
  val value: T
class C:
  extension (b: Box) def f: b.T = b.value
object Main:
  def main(args: Array[String]): Unit =
    val b = new Box { type T = Int; val value = 12 }; println(new C().f(b))
