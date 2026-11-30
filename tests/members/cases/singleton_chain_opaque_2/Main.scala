trait O { opaque type T = Int; def make: T = 1 }
object A extends O
def check(v: A.T): A.T = {
  val p1: A.type = A
  val p2: p1.type = p1
  val result: p2.T = v
  result
}
@main def run(): Unit = println(1)
