class Mark(c: Class[?]) extends scala.annotation.StaticAnnotation
class C[T] { def f(@Mark(classOf[T]) x: T): T = x }
