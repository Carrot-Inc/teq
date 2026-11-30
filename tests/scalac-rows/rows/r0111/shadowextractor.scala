case class C(x: Int)
object E:
  def unapply(x: Int): Some[Int] = Some(x)
@main def probe(): Unit =
  val C = E
  println(1 match { case C(x) => x })
