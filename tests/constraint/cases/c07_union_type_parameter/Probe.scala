object Main {
 def pick[A, B >: String](x: A | B): List[A] = Nil
 def outer[T <: String](x: T) = {
  val y = pick(x)
  summon[y.type <:< List[Nothing]]
  y
 }
}
