trait Outer {
  type T
  trait L { def left: Outer.this.T }
  trait R { def right: Outer.this.T }
}
trait Client {
  val a: Outer
  val b: Outer
  trait Both extends a.L, b.R
  def left(x: Both): a.T = x.left
  def right(x: Both): b.T = x.right
}
@main def run(): Unit = println(1)
