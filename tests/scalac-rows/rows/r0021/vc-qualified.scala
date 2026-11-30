class V(val n: Int) extends AnyVal
object Keys:
  val key = new V(1)
@main def run(): Unit =
  val Keys.key = new V(1)
  println("ok")
