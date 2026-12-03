object Probe {
val text: "ok" = "ok"
type M[X] = X match { case String => String; case _ => Int }
def result(x: Any): Boolean = x match { case _: M[text.type] => true; case _ => false }
}
