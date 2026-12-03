object Probe {
trait Mark
type M[X] = X match { case String => String; case _ => Int }
def seed: M[String & Mark] = ???
val inferred = seed
val result: String = inferred
}
