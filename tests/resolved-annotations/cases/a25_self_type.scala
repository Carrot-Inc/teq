class Mark(i: Int) extends scala.annotation.StaticAnnotation
trait A { self: A @Mark("bad") => }
