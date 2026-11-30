trait A { def f: String }; trait B[T] { def f: Int }; object Main { def pick[T <: A & B[T]](x: T): String = x.f; def main(args: Array[String]): Unit = println("ok") }
