object Defs { opaque type O = String }
object Probe {
type M[X] = X match { case String => String; case _ => Int }
val result = summon[scala.reflect.ClassTag[M[Defs.O]]]
}
