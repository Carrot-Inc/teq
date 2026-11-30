def f(x: "a" | "b"): Int = x match {
  case "a" => 1
  case "b" => 2
}
@main def run(): Unit = println(f("b"))
