trait A[X] { type T = X }
trait B { self: A[Int] =>
  def value: this.T = 42
}
class C extends A[Int] with B
@main def run(): Unit = println(new C().value)
