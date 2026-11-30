val n: Null = null
inline def f(inline x: Any): String = inline x match
  case null => "null"
  case _ => "other"
@main def run(): Unit = println(f(n))
