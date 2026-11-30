val a: Any = 1
def f(x: Any): Int = x match {
  case `a` => 1
  case `a` => 2
  case _ => 3
}
@main def run(): Unit = println(f(1))
