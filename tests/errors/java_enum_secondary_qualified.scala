package pp
class Other
object Obj:
  enum F(o: Array[Other], u: Unit) extends java.lang.Enum[F]:
    def this() = this(Array.empty[Other], ())
    case A extends F(Array.empty[Other], ())
enum G extends java.lang.Enum[G]:
  def this(n: Int) = this()
  case A

// expect: 5:18: error: wrong number of arguments at constructors for (o: pp.Other[], u: scala.runtime.BoxedUnit, _$name: String, _$ordinal: Int):
// expect+   pp.Obj.F: (F.this.<init> :
// expect+   (o: pp.Other[], u: scala.runtime.BoxedUnit, _$name: String, _$ordinal: Int):
// expect+     pp.Obj.F
// expect+ ), expected: 4, found: 2
// expect: 8:22: error: wrong number of arguments at constructors for (_$name: String, _$ordinal: Int): pp.G: (G.this.<init> : (_$name: String, _$ordinal: Int): pp.G), expected: 2, found: 0
// expect: 2 errors found
