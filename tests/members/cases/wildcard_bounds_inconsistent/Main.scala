class C[A <: CharSequence, B <: A]
type X = C[? >: Int, Int]
@main def run(): Unit = println(1)
