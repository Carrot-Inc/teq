class Box[+A] { def plus[B >: A](x: Box[B]): Box[B] = x }
object Main {
 val empty: Box[Nothing] = new Box[Nothing]
 def f[T]: Box[T] = List(empty,empty).reduceOption(_.plus(_)).getOrElse(empty)
}
