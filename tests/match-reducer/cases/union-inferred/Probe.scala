object Probe {
type M[X] = X match { case Int => Int; case String => String; case _ => Boolean }
def seed: M[String | Int] = ???
val inferred = seed
val result: Boolean = inferred
}
