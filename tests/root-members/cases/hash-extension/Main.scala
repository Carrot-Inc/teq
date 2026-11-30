object Imported:
  extension (x: Any) def ## : Int = 99

import Imported.*
@main def probe(): Unit =
  val number: Any = 1
  println(number.##)
