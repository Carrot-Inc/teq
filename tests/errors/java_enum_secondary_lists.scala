enum Lists(x: Int)(xs: List[String]) extends java.lang.Enum[Lists]:
  def this() = this(0)(Nil)
  case A extends Lists(1)(Nil)

// expect: 2:16: error: wrong number of arguments at constructors for (x: Int, xs: scala.collection.immutable.List, _$name: String, _$ordinal: Int):
// expect+   Lists: (Lists.this.<init> :
// expect+   (x: Int, xs: scala.collection.immutable.List, _$name: String, _$ordinal: Int)
// expect+     : Lists
// expect+ ), expected: 4, found: 2
// expect: 1 error found
