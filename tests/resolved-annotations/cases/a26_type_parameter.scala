class Mark(i: Int) extends scala.annotation.StaticAnnotation
class C[@Mark("bad") T]
