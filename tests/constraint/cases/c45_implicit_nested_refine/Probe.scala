trait TC[A] { type Out }
object Main {
 type Aux[A] = TC[A] { type Out = List[A] }
 given [A]: Aux[A] = new TC[A] { type Out = List[A] }
 def f[A](a:A)(using t:TC[A]): t.Out = ???
 val y = f("x")
 summon[y.type <:< List[String]]
}
