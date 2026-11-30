@main def probe(): Unit =
  val value: Any = "inside"
  println(value.`$isInstanceOf$`[String])
  println(value.`$asInstanceOf$`[String])
