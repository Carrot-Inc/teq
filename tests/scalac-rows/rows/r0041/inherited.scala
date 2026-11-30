trait A:
  extension (x: Int) def pick: String = "int"
trait B:
  extension (x: String) def pick: String = "string"
object O extends A, B
@main def test(): Unit = println(O.pick(1))
