inline def f(inline x: Any): String = inline x match
  case 1 => "int"
  case _ => "other"
@main def run(): Unit = println(f(1L))
