trait O[X] { type F[A <: X, B <: A] = B match { case Int => X; case _ => String } }
object X extends O[Any]
val x: X.F[Int, Int] = 1
@main def run(): Unit = println(x)
