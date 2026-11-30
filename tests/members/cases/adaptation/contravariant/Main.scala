class Contra[-A]
trait Box { type T >: String <: AnyRef; def value: Contra[T] }
object Test { def box: Box = ???; val result = box.value; val reveal: Nothing = result }
