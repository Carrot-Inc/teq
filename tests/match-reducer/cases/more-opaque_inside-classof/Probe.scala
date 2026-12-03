
object Probe {
opaque type O = String
type M[X] = X match { case String => String; case _ => Int }
val result = classOf[M[O]]
}
