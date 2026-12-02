class Box[A]
trait TC[A]
object Main {
 given TC[String] = new TC[String] {}
 def f[A >: String <: CharSequence](using TC[A]): Box[A] = new Box[A]
 val y = f
 summon[y.type <:< Box[String]]
}
