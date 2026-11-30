enum Secondary(val x: Int) extends java.lang.Enum[Secondary]:
  def this() = this(1)
  case A extends Secondary()

// expect: 2:16: error: wrong number of arguments at constructors for (x: Int, _$name: String, _$ordinal: Int): Secondary: (Secondary.this.<init> : (x: Int, _$name: String, _$ordinal: Int): Secondary), expected: 3, found: 1
// expect: 1 error found
