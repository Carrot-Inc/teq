class Inv[A]
trait Box { type T >: String <: AnyRef; def value: Inv[T] }
object Test { def box: Box = ???; val result = box.value; val reveal: Nothing = result }
