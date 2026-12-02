enum Term[A] { case S(s: String) extends Term[String]; case I(i: Int) extends Term[Int] }
object Main {
 def run[A](x: Term[A]): A = x match {
  case Term.S(s) => s
  case Term.I(i) => i
 }
}
