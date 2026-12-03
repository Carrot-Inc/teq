object Probe {
  class Inv[A]
  type M[X] = X match { case Inv[Inv[Inv[Int]]] => Int; case _ => String }
  val x: M[Inv[Inv[Inv[String]]]] = "ok"
}
