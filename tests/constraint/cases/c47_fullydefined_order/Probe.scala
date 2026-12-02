class Box[A]
object Main {
 def choose[A,B >: A](f:A=>B):Box[(A,B)] = new Box
 val y=choose(x=>x)
 summon[y.type <:< Box[(Any,Any)]]
}
