object Probe {
class Base[A]
class Sub extends Base[String]
type M[X] = X match { case Base[a] => a }
def seed: M[Sub] = ???
val inferred = seed
val result: String = inferred
}
