trait Evidence[A]
object Main {
 given Evidence[CharSequence] = new Evidence[CharSequence] {}
 def f[A <: CharSequence](using Evidence[A]): List[A] = Nil
 val y = f
 summon[y.type <:< List[CharSequence]]
}
