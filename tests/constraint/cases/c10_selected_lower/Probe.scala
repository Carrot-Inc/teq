trait Evidence[A]
object Main {
 given Evidence[String] = new Evidence[String] {}
 def f[A >: String](using Evidence[A]): List[A] = Nil
 val y = f
 summon[y.type <:< List[String]]
}
