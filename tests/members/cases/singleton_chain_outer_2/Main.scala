class Owner { type T; object box { type Elem = Owner.this.T } }
def check(a: Owner)(v: a.T): a.T = {
  val p1: a.box.type = a.box
  val p2: p1.type = p1
  val result: p2.Elem = v
  result
}
@main def run(): Unit = println(1)
