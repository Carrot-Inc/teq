class Choices:
  def equals(other: Choices): Boolean =
    println("equals(Choices)")
    false
  def toString(n: Int): String = "toString(Int)"
  def ==(left: String, right: String): Boolean = false

@main def probe(): Unit =
  val x = new Choices
  println(x.toString(7))
  println(x.toString().startsWith("Choices@"))
  println(x.equals(x))
  println(x.equals(x: Any))
  println(x == x)
  println(x.==("a", "b"))
