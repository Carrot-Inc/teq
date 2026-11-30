enum E:
  case A
def make(): E.type =
  println("make")
  E
@main def test(): Unit =
  val f: String => E = make().valueOf
  println(f("A"))
