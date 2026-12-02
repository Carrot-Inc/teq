type Elem[X] = X match { case List[t] => t }
trait TC[A]
object Main {
 given [A]: TC[Elem[List[A]]] = new TC[Elem[List[A]]] {}
 val y = summon[TC[String]]
 summon[y.type <:< TC[String]]
}
