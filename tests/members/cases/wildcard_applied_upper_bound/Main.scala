trait X[A] { def get: A }; trait C[T <: X[String]] { def value: T }; object Main { def f(c: C[?]): String = c.value.get; def main(args: Array[String]): Unit = println("ok") }
