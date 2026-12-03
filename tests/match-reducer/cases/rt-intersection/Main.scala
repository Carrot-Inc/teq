// targets: interp jvm js
object Probe {
trait Mark
type M[X] = X match { case String => String; case _ => Int }
def result(x: Any): Boolean = x match { case _: M[String & Mark] => true; case _ => false }
}

@main def test(): Unit = { println(Probe.result("ok")); println(Probe.result(1)) }
