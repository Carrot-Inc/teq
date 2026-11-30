trait Outer { type T; trait Base { def f(x: T): Int; def f(x: Boolean): Int = 2 } }
trait Refined extends Outer {
  trait L0 {
  trait L1 {
  trait L2 {
  trait L3 {
  trait L4 {
  trait L5 {
  trait L6 {
  trait L7 {
  trait L8 {
  class C extends Base { override def f(x: Refined.this.T): Int = 1; def f(x: String): Int = 3 }
}
}
}
}
}
}
}
}
}
}
@main def run(): Unit = println(1)
