object O:
  println("init")
inline def f(inline x: Any): Int = inline x match
  case _ => 1
@main def run(): Unit = println(f(O))
