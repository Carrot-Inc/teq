package secondarylayout

class Outer:
  class Inner(val explicit: Outer, val value: Int):
    def this(x: Outer) = this(x, 1)
    def this(x: Object) = this(Outer.this, 2)
    def enclosing: Outer = Outer.this
  private[secondarylayout] final class Quiet(val supplied: Outer):
    def this(o: Object) = this(o.asInstanceOf[Outer])
