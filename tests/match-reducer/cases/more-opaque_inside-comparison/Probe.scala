
object Probe {
opaque type O = String
type M[X] = X match { case String => String; case _ => Int }
type R[X] = X match { case _ => String }; def result(x: M[O]): R[Int] = x
}
