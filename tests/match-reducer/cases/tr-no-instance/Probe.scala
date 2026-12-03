object Probe {
  class Box[+A](val value: A)
  type M[X] = X match { case Box[a] => a }
  def f(x: Int): M[Box[? <: String]] = x
}
