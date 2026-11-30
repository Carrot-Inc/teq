trait O { type T; class C[A <: T] }
object X extends O { type T = Int }
val x = new X.C[Int]
@main def run(): Unit = println(1)
