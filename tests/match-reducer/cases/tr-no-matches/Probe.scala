object Probe {
  type M[X] = X match { case Int => String; case Boolean => Long }
  def f(x: String): M[String] = x
}
