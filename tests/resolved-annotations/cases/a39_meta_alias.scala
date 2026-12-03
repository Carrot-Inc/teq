class Mark(s: String) extends scala.annotation.StaticAnnotation
object Tags { type Get = Mark @scala.annotation.meta.getter }
class C(@Tags.Get("mark") val x: Int)
