object Probe {
val text: "ok" = "ok"
type M[X] = X match { case String => String; case _ => Int }
val result = classOf[M[text.type]]
}
