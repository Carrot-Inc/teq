trait A:
  extension (x: Int) def pick(y: Int): String = "int"
trait B:
  extension (x: Int) def pick(y: String): String = "string"
trait C extends A, B
given C = new C {}
@main def test(): Unit = println(1.pick(1))
