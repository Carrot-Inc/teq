class Mark(i: Int) extends scala.annotation.StaticAnnotation
object O { extension (@Mark("bad") x: Int) def twice = x + x }
