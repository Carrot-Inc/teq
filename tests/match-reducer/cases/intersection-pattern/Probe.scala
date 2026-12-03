object Probe {
trait Mark
type M[X] = X match { case String => String; case _ => Int }
def result(x: Any): Boolean = x match { case _: M[String & Mark] => true; case _ => false }
}
