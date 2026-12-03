object Defs { opaque type O = String }
object Probe {
type M[X] = X match { case String => String; case _ => Int }
type R[X] = X match { case _ => String }; def result(x: M[Defs.O]): R[Int] = x
}
