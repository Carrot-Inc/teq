sealed trait S[A]
case object A extends S["a"]
case object B extends S["b"]
def f(x: S["a"]): Int = x match {
  case A => 1
}
@main def run(): Unit = println(f(A))
