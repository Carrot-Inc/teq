object Probe {
  type Inner[X] = X match { case Int => String }
  type Outer[X] = Inner[X] match { case Boolean => Int }
  def f(x: Int): Outer[Int] = x
}
