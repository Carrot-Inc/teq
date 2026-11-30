class Root[A] {
  class L1 {
    class L2 {
      def get: A = ???
    }
  }
}
def read(r: Root[String])(p1: r.L1)(p2: p1.L2): String = p2.get
@main def run(): Unit = println(1)
