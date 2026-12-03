object Probe {
  type M[X] = X match { case String => String; case _ => Int }
  def f(x: Boolean): M[Int & String] = x
}
