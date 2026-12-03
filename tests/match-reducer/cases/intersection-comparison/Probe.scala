object Probe {
trait Mark
type M[X] = X match { case String => String; case _ => Int }
type R[X] = X match { case _ => String }
def result(x: M[String & Mark]): R[String & Mark] = x
}
