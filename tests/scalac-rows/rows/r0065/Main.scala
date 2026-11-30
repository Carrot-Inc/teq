inline def choose(inline x: Boolean): String = inline if x then "true" else "false"
@main def run(): Unit =
  println(choose(9007199254740992L < 9007199254740993L))
  println(choose(9007199254740993L > 9007199254740992L))
