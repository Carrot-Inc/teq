def unreachable(value: Nothing): String = value.toString
def generic[A](value: A): String = value.toString

@main def probe(): Unit =
  val empty: Null = null
  println(empty.##)
  println(empty == null)
  val choice: String | Int = "union"
  val single: "one" = "one"
  println(choice.toString)
  println(generic(7))
  println(single.toString)
  println(Array(3, 5).clone().length)
