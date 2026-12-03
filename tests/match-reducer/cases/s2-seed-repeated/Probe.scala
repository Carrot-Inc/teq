object Probe {
  type M[X] = X match { case Int => String }
  def seed: M[String] = ???
  val first = seed
  val second = seed
  def third: M[String] = seed
}
