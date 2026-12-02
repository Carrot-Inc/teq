class Box[A](val x:A)
object Main {
 def make[A](x:A) = new Box[A](x)
 val y = make(if true then "x" else 1)
 summon[y.type <:< Box[String | Int]]
}
