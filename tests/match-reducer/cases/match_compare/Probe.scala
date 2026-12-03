object Probe {
  type M[X] = X match { case Int => String; case _ => Boolean }
  type N[X] = X match { case Int => String }
  def f[A](x: M[A]): N[A] = x
}
