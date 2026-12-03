object Probe {
class Base[A]
class Sub extends Base[String]
type M[X] = X match { case Base[a] => a }
def result(x: Any): Boolean = x match { case _: M[Sub] => true; case _ => false }
}
