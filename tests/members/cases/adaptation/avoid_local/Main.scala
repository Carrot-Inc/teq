class Inv[A]
trait Box { type T >: String <: AnyRef; def value: Inv[T] }
object Test { def result = { val b: Box = ???; b.value }; val reveal: Nothing = result }
