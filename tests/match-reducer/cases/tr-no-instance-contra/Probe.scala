object Probe {
  trait Sink[-A]
  type M[X] = X match { case Sink[a] => a }
  def f(x: Int): M[Sink[? >: String]] = x
}
