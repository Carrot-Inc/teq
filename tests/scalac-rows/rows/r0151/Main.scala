sealed trait S
case object A extends S
case object B extends S
def f(x: S & Product): Int = x match {
  case A => 1
}
@main def run(): Unit = println(f(A))
