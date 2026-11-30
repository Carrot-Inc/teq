def f(x: Any): Int = x match {
  case _: Double => 1
  case _: Int => 2
  case _ => 3
}
@main def run(): Unit = println(f(1))
