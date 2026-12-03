object Probe {
  type M[X] = X match { case List[a] => a; case _ => Int }
  def f[A](x: String): M[A] = x
}
