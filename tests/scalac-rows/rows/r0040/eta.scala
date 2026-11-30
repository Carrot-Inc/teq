class Ops:
  extension (x: Int) def twice: Int = x * 2
def make(): Ops =
  println("make")
  new Ops
@main def test(): Unit =
  val f: Int => Int = make().twice
  println("ready")
  println(f(2))
  println(f(3))
