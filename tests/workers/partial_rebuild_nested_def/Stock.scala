package rebuilt

class Inner:
  object N:
    println("n-init")
    val k = 5
  val n = N

object Holder:
  println("holder-init")
  val inner = new Inner
