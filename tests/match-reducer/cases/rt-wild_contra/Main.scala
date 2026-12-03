// targets: interp jvm js
object Probe {
trait Sink[-A]
type M[X] = X match { case Sink[a] => a }
def result(x: Any): Boolean = x match { case _: M[Sink[? >: String]] => true; case _ => false }
}

@main def test(): Unit = { println(Probe.result("ok")); println(Probe.result(1)) }
