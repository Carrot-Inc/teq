object Main {
 type Id[X] = X
 def local[A] = {
  def f[F[_]](x:F[A]) = x
  f[Id]
 }
 val y = local[String]("ok")
 summon[y.type <:< String]
}
