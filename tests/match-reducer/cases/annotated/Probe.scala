import scala.annotation.StaticAnnotation
class Mark extends StaticAnnotation
object Probe { type M[X] = X match { case List[a] => a }; val x: M[List[String] @Mark] = "ok" }
