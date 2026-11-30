trait Base { type T = Int }
class L extends Base
class R extends Base
def read(x: L | R)(y: x.T): Int = y
@main def run(): Unit = println(1)
