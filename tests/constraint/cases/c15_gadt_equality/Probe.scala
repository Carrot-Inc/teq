enum Eq[A,B] { case Refl[T]() extends Eq[T,T] }
object Main {
 def cast[A,B](e: Eq[A,B], x: A): B = e match {
  case Eq.Refl() => x
 }
}
