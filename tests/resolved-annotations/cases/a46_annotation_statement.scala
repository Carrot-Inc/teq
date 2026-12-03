class Mark(x: Int) extends scala.annotation.StaticAnnotation
@Mark({ val x = 1; x }) class C
