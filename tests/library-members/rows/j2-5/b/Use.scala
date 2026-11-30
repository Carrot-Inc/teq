package inheritedoverloads

class First extends A with T[Int]
class Second extends B with T[Int]
object Use:
  def read(t: T[Int]): Int = t.f(3)
