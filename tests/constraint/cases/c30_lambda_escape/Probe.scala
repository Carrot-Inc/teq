object Main {
 def take[A,B <: A](f: A => B): (List[A],List[B]) = (Nil,Nil)
 val y = take(x => x)
 summon[y.type <:< (List[Any],List[Any])]
}
