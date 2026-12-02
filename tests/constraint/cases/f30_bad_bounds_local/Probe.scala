object Main {
def f = {
  trait B { type T >: String <: String & Int }
  def id[A](x: A, y: A): A = x
  val b = null.asInstanceOf[B]
  id("ok", null.asInstanceOf[b.T])
}
val y = f
summon[y.type <:< String]
def main(args: Array[String]): Unit = println("ok")
}
