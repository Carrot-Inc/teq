object O { class Mark(i: Int) extends scala.annotation.StaticAnnotation; @Mark(1) def f = 1 }
object Client { class Mark(s: String) extends scala.annotation.StaticAnnotation; def g = O.f }
