class Parent:
  def choose(x: String): Int = 0
class Child extends Parent:
  inline def choose(inline x: Int): Int = inline if x == 1 then 10 else 20
@main def probe(): Unit = println(new Child().choose(1))
