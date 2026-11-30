trait A { type T; def value: T }
object Dep { def f(x: A): x.T = x.value }
object Paths {
  val a: A = new A { type T = Int; def value = 1 }
  def x: a.type = a
  def result: a.T = Dep.f(Paths.x)
}
@main def run(): Unit = {
  println(Paths.result)
}
