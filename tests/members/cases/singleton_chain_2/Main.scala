trait Box { type T }
def read(a: Box)(v: a.T): a.T = {
  val p1: a.type = a
  val p2: p1.type = p1
  val result: p2.T = v
  result
}
@main def run(): Unit = println(1)
