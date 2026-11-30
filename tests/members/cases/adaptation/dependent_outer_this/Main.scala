trait A { type T; def value: T }
object Dep { def f(x: A): x.T = x.value }
abstract class Outer(val v: A) extends A {
  class Inner { def result: Outer.this.T = Dep.f(Outer.this) }
}
class Item extends A { type T = Int; def value = 1 }
@main def run(): Unit = {
  val outer = new Outer(new Item) { type T = Int; def value = 2 }
  println(new outer.Inner().result)
}
