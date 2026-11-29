// A signature may mention M[CharSequence] without forcing its reduction.
type M[X] = X match
  case String => 1
  case _ => 0
def f(x: M[CharSequence]): Unit = ()

@main def run(): Unit = ()
