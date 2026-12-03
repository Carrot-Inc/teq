object Probe {
  type M[X] = X match { case String => String; case _ => Int }
  def f(x: M[Int & String]): String = x
}
