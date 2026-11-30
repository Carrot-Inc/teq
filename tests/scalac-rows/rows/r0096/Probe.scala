class Box { type T = Int }
def make(using Int): Box = new Box
given Int = 0
val x: make.T = 1
@main def run(): Unit = println(x)
