trait O[X] { type F[A <: X, B <: A] = (A, B) }
object X extends O[Any]
val x: X.F[Int, Int] = (1, 2)
@main def run(): Unit = println(x)
