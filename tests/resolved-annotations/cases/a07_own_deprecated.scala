package plant
class deprecated(s: String, v: String) extends scala.annotation.StaticAnnotation
object O { @deprecated("fake", "1") def f = 1; def g = f }
