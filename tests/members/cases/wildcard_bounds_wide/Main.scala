class C[A, B <: A]
type X = C[? >: String, String]
@main def run(): Unit = println(1)
