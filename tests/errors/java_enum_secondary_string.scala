enum T(val x: Int) extends java.lang.Enum[T]:
  def this(s: String) = this(s.length)
  case A extends T(1)

// expect: 2:25: error: wrong number of arguments at constructors for (x: Int, _$name: String, _$ordinal: Int): T: (T.this.<init> : (x: Int, _$name: String, _$ordinal: Int): T), expected: 3, found: 1
// expect: 1 error found
