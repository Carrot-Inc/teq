//> using options -source:3.3

object Probe {
type Aux[A] = { type T = A }; class C { type T = String }; type M[X] = X match { case Aux[a] => a }
type R[X] = X match { case _ => String }; def result(x: M[C]): R[Int] = x
}
