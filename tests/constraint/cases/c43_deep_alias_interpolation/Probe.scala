object Main {
 type Out[A,B] = (List[A],List[B])
 def choose[A,B >: A](f:A => B): Out[A,B] = (Nil,Nil)
 val y = choose(x => x)
 summon[y.type <:< (List[Any],List[Any])]
}
