trait C[A] { type T = A }
object Test { def read(c: C[? <: String]): c.T = ???; def result(c: C[? <: String]): String = read(c) }
