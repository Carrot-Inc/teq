object O { val n: Int = 1 }
case class C(x: O.n.type) { override def productElement(i: Int): Any = { println("element"); x } }
@main def run(): Unit = { C(O.n).hashCode(); println("done") }
