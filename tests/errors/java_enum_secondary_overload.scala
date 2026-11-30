enum Over(val n: Int) extends java.lang.Enum[Over]:
  def this(s: String) = this(s.length)
  def this() = this("x")
  case A extends Over(1)

// expect: 2:25: error: wrong number of arguments at constructors for (n: Int, _$name: String, _$ordinal: Int): Over: (Over.this.<init> : (n: Int, _$name: String, _$ordinal: Int): Over), expected: 3, found: 1
// expect: 3:16: error: wrong number of arguments at constructors for (s: String, _$name: String, _$ordinal: Int): Over: (Over.this.<init> : (s: String, _$name: String, _$ordinal: Int): Over), expected: 3, found: 1
// expect: 2 errors found
