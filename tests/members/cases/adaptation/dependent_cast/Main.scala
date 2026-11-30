trait A { type T; def value: T }
object Dep { def f(x: A): x.T = x.value }
def result(a: A): a.T = Dep.f(a.asInstanceOf[a.type])
class Item extends A { type T = Int; def value = 1 }
@main def run(): Unit = {
  println(result(new Item))
}
