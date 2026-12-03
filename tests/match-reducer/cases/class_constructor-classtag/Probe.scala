object Probe {
class Base[A]
class Sub extends Base[String]
type M[X] = X match { case Base[a] => a }
val result = summon[scala.reflect.ClassTag[M[Sub]]]
}
