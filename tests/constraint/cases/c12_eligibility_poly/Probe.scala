trait TC[A]
object Main {
 given [A <: CharSequence]: TC[List[A]] = new TC[List[A]] {}
 val y = summon[TC[List[String]]]
 summon[y.type <:< TC[List[String]]]
}
