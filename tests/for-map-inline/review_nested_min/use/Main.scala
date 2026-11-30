package fd
class Box(val value: Int):
  inline def map(f: Int => Int): Box = make(value, f)
inline def make(value: Int, f: Int => Int): Box =
  println("map ran")
  new Box(f(value))
@main def run(): Unit =
  val result = for x <- new Box(2) yield x
  println(result.value)
