trait Factory { def value: List[Nothing] }
class Impl extends Factory {
 def pick[A, B >: String](x: A | B): List[A] = Nil
 override val value = pick("text")
}
