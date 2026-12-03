object Probe {
trait Mark
type M[X] = X match { case String => String; case _ => Int }
val result = summon[scala.reflect.ClassTag[M[String & Mark]]]
}
