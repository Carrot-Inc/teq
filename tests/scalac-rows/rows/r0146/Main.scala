def f(x: (Array[Int] | Array[String], Boolean)): Int = x match {
  case (_: Array[String], _) => 1
  case (_: Array[Int], _) => 2
}
@main def run(): Unit = println(f((Array(1), true)))
