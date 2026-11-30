trait C[+A]
trait Box { type T <: String; def value: C[T] }
def box(): Box = ???
def test: C[String] = box().value
