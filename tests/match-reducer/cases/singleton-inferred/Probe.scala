object Probe {
val text: "ok" = "ok"
type M[X] = X match { case String => String; case _ => Int }
def seed: M[text.type] = ???
val inferred = seed
val result: String = inferred
}
