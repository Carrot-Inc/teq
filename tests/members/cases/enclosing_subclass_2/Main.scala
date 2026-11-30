class Root { type T;
  class L1 {
    class L2 {
      def get: Root.this.T = ???
    }
  }
}
trait Client {
  val r: Root
  val p1: r.L1
  class Child extends p1.L2
  def read(x: Child): r.T = x.get
}
@main def run(): Unit = println(1)
