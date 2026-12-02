class Box[A]
trait TC[A]
object Main {
 given TC[String] = new TC[String] {}
 def f[A,B <: A](using TC[B]): Box[A] = new Box[A]
 val y = f
 summon[y.type <:< Box[Any]]
}
