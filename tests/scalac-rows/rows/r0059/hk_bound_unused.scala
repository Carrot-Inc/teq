def f[F[X] <: List[X]](x: F[Int] = Option(1)) = x
@main def test(): Unit = println("ok")
