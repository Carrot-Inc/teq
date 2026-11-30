class C[A >: String <: CharSequence, B <: A]
type X = C[? >: String, String]
@main def run(): Unit = println(1)
