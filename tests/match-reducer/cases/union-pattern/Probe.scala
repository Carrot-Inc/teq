object Probe {
type M[X] = X match { case Int => Int; case String => String; case _ => Boolean }
def result(x: Any): Boolean = x match { case _: M[String | Int] => true; case _ => false }
}
