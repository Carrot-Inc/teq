class C
val stable = new C
inline def f(inline x: Any): String = inline x match
  case `stable` => "same"
  case _ => "other"
@main def run(): Unit = println(f(stable))
