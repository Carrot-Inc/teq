object Probe {
  type M[X] = X match { case Int => Boolean; case String => String }
  val x: M[String] = "ok"
}
