// targets: interp jvm js
object Probe {
class Box[+A](val value: A)
type M[X] = X match { case Box[a] => a }
def result(x: Any): Boolean = x match { case _: M[Box[? <: String]] => true; case _ => false }
}

@main def test(): Unit = { println(Probe.result("ok")); println(Probe.result(1)) }
