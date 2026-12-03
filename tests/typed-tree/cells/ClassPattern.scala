// a class pattern over a case class with a second parameter list
case class K(a: Int)(val b: Int)
object ClassPattern {
  def m(k: Any): Int = k match {
    case K(a) => a
    case _ => 0
  }
}
