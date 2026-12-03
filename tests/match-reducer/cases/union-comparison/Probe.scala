object Probe {
type M[X] = X match { case Int => Int; case String => String; case _ => Boolean }
type R[X] = X match { case _ => Boolean }
def result(x: M[String | Int]): R[String | Int] = x
}
