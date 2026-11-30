package overloadedlayout

class Outer:
  final class Inner[F[X] <: Array[Array[X]]](val explicit: Outer, x: F[Int]):
    def this(o: Outer, x: Object) = this(o, x.asInstanceOf[F[Int]])
    def prefix: Outer = Outer.this
