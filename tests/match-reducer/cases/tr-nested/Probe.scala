object Probe {
  type Inner[X] = X match { case Int => String; case _ => Boolean }
  type Outer[X] = Inner[X] match { case String => Int; case _ => Long }
  def f[A](x: String): Outer[A] = x
}
