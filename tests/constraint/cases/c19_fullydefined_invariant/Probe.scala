class Box[A]
object Main {
 def make[A <: CharSequence]: Box[A] = new Box[A]
 val y = make
 summon[y.type <:< Box[CharSequence]]
}
