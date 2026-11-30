trait A { def f: String }; trait B[T] { def f: Int }
def read[T <: A & B[T]](x: T): String & Int = x.f
