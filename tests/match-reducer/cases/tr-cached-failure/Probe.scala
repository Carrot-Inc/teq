object Probe {
  type M[X] = X match { case List[a] => a; case _ => Int }
  def g[A](y: M[A]): M[A] = y
  def f[A](x: String): M[A] = x
}
