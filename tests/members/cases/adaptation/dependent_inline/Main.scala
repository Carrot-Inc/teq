trait A { type T; def value: T }
object Dep {
  def f(x: A): x.T = x.value
  def literal(x: Int): x.type = x
}
object Paths {
  inline def n: 1 = 1
  val a: A = new A {
    type T = Int
    def value: Int = (Dep.literal(Paths.n): 1)
  }
  inline def x: a.type = a
  def result: a.T = Dep.f(Paths.x)
}
@main def run(): Unit = println(Paths.result)
