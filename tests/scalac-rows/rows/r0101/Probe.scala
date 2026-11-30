trait A { type T <: Product }
trait B { type T <: Serializable }
trait C { self: A & B =>
  def f(t: this.T): Product = t
  def g(t: this.T): Serializable = t
}
@main def run(): Unit = println(1)
