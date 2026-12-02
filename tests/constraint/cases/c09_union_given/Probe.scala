trait Box[A]
object Main {
 given [A, B >: String](using String): Box[A | B] = new Box[A | B] {}
 given String = "text"
 val y = summon[Box[String]]
 summon[y.type <:< Box[String]]
}
