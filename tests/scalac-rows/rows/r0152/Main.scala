object E { def unapply(x: Int): Option[Int] = Some(x) }
def f(x: Int): Int = x match {
  case E(1) => 1
  case E(1) => 2
  case _ => 3
}
@main def run(): Unit = println(f(1))
