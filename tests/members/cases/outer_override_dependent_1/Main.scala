trait Outer { type T; trait Base { def f(x: T): Int; def f(x: Boolean): Int = 2 } }
trait Refined extends Outer {
  trait L0 {
  class C extends Base { override def f(x: Refined.this.T): Int = 1; def f(x: String): Int = 3 }
}
}
@main def run(): Unit = println(1)
