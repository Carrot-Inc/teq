case class P(m: Int)
class C extends P(2) { override final val m = 7 }
@main def main(): Unit = {
  val c = new C
  val p: P = c
  println("toString " + p.toString)
  println("productElement " + p.productElement(0))
  println("productIterator " + p.productIterator.toList)
  println("equals " + (p == P(7)))
  println("hashCode " + (p.hashCode == P(7).hashCode))
  println("copy " + p.copy())
  println("unapply " + (p match { case P(x) => x }))
  println("accessor " + p.m)
}
