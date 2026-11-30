def f(x: (Any, Boolean)): Int = x match {
  case (_: Double, _) => 1
  case (_: Int, _) => 2
  case _ => 3
}
@main def run(): Unit = println(f((1, true)))
