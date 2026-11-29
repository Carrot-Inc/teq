package rebuilt

class Inner:
  object N:
    println("n-init")
    val k = 5
  def n = N

object Holder:
  println("holder-init")
  val inner = new Inner
