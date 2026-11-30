enum U extends java.lang.Enum[U]:
  def this(n: Int) = this()
  case A

// expect: 2:22: error: wrong number of arguments at constructors for (_$name: String, _$ordinal: Int): U: (U.this.<init> : (_$name: String, _$ordinal: Int): U), expected: 2, found: 0
// expect: 1 error found
