object Probe {
  type M[X] = X match { case Int => Int; case _ => String }
  def f[A0 <: A1, A1 <: A2, A2 <: A3, A3 <: String](x: M[A0]): String = x
}
