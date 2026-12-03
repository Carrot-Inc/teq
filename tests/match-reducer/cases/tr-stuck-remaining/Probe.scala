object Probe {
  type M[X] = X match { case List[a] => a; case Option[b] => b; case _ => Int }
  def f[A](x: String): M[A] = x
}
