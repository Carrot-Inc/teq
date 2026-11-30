final case class C(x: Boolean)
object E { def unapply(c: C): Some[Boolean] = Some(c.x) }
def f(c: C): Int = c match {
  case E(true) => 1
  case E(false) => 2
}
@main def run(): Unit = println(f(C(false)))
