class Root { type T;
  class L1 {
    class L2 {
      def get: Root.this.T = ???
    }
  }
}
def read(r: Root)(p1: r.L1)(p2: p1.L2): r.T = p2.get
@main def run(): Unit = println(1)
