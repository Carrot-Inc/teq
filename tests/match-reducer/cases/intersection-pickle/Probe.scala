object Probe {
trait Mark
type M[X] = X match { case String => String; case _ => Int }
def result: M[String & Mark] = ???
}
