package outerlayout

class Outer(val value: Int):
  final class NeedsOuter(val up: Outer, val label: String):
    def this(label: String) = this(Outer.this, label)
    def value: Int = Outer.this.value + up.value
  final class NoRead(val up: Outer, val label: String):
    def this(up: Outer) = this(up, "")
