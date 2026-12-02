trait TC[A]
object Main {
 given TC[String] = new TC[String] {}
 def f[A,B >: String](x: A | B)(using TC[B]): List[A] = Nil
 val y = f("s")
 summon[y.type <:< List[Nothing]]
}
