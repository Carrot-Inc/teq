class Mark[T] extends scala.annotation.StaticAnnotation
class C[T] { def f(@Mark[T] x: T): T = x }
