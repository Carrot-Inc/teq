class Box[A](val x:A)
object Main {
 def make[A](x:A) = new Box[A](x)
 def value: String | Int = "x"
 val y = make(value)
 summon[y.type <:< Box[String | Int]]
}
