object Probe {
val text: "ok" = "ok"
type M[X] = X match { case String => String; case _ => Int }
def result: M[text.type] = ???
}
