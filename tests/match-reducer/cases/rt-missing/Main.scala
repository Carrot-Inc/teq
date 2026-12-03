// targets: interp jvm js
object Probe {
type M[F[_], X] = X match { case F[a] => a; case _ => String }
type K[A] = Int
type N[X] = M[K,X]
def result(x: Any): Boolean = x match { case _: N[String] => true; case _ => false }
}

@main def test(): Unit = { println(Probe.result("ok")); println(Probe.result(1)) }
