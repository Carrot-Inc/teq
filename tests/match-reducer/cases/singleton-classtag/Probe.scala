object Probe {
val text: "ok" = "ok"
type M[X] = X match { case String => String; case _ => Int }
val result = summon[scala.reflect.ClassTag[M[text.type]]]
}
