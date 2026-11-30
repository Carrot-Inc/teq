trait A { type T <: Product }
trait B { type T <: Serializable }
trait C extends A with B {
  def f(t: T): Product = t
  def g(t: T): Serializable = t
}
@main def run(): Unit = println(1)
