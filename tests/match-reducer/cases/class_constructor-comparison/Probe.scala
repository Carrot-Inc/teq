object Probe {
class Base[A]
class Sub extends Base[String]
type M[X] = X match { case Base[a] => a }
type R[X] = X match { case _ => String }
def result(x: M[Sub]): R[Sub] = x
}
