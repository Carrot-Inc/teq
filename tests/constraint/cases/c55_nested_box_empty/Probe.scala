class Box[+A] { def plus[B >: A](other:Box[B]):Box[B]= ??? }
object Main {
 val empty:Box[Nothing]= ???
 def f[T]:Box[T]=List(empty,empty).reduceOption(_.plus(_)).getOrElse(empty)
 val y=f[String]
 summon[y.type <:< Box[String]]
}
