class Root { type T;
  class L1 {
    def get: Root.this.T = ???
  }
}
trait Client {
  val r: Root
  class Child extends r.L1
  def read(x: Child): r.T = x.get
}
@main def run(): Unit = println(1)
