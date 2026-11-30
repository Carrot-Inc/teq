trait O[X] { type F[A <: X] = A match { case Int => Int; case _ => String } }
object X extends O[Int]
val x: X.F[Int] = 1
@main def run(): Unit = println(x)
