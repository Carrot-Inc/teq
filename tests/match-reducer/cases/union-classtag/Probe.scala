object Probe {
type M[X] = X match { case Int => Int; case String => String; case _ => Boolean }
val result = summon[scala.reflect.ClassTag[M[String | Int]]]
}
