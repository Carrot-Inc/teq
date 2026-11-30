trait O { type T; type F = [A <: T] =>> List[A] }
object X extends O { type T = Int }
val x: X.F[Int] = List(1)
@main def run(): Unit = println(x)
