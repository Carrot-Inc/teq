object Probe {
type M[X] = X match { case Int => Int; case String => String; case _ => Boolean }
val result = classOf[M[String | Int]]
}
