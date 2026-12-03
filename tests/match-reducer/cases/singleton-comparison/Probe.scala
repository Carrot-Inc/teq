object Probe {
val text: "ok" = "ok"
type M[X] = X match { case String => String; case _ => Int }
type R[X] = X match { case _ => String }
def result(x: M[text.type]): R[text.type] = x
}
