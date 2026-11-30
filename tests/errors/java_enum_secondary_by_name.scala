enum ByName(x: => Int) extends java.lang.Enum[ByName]:
  def this() = this(1)
  case A extends ByName(1)

// expect: 2:16: error: wrong number of arguments at constructors for (x: Function0, _$name: String, _$ordinal: Int): ByName: (ByName.this.<init> : (x: Function0, _$name: String, _$ordinal: Int): ByName), expected: 3, found: 1
// expect: 1 error found
