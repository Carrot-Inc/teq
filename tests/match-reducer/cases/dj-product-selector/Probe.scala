object Probe {
  case class Box[+A](value: A)
  type M[X] = X match { case Box[Int] => Int; case _ => String }
  val x: M[Box[String]] = "ok"
}
