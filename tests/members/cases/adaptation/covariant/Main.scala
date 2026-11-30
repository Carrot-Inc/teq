class Co[+A]
trait Box { type T >: String <: AnyRef; def value: Co[T] }
object Test { def box: Box = ???; val result = box.value; val reveal: Nothing = result }
