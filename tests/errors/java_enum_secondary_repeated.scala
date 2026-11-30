enum Repeat(x: Int*) extends java.lang.Enum[Repeat]:
  def this(s: String) = this(1, 2)
  case A extends Repeat(1)

// expect: 2:25: error: wrong number of arguments at constructors for (x: scala.collection.immutable.Seq, _$name: String, _$ordinal: Int): Repeat: (Repeat.this.<init> :
// expect+   (x: scala.collection.immutable.Seq, _$name: String, _$ordinal: Int): Repeat), expected: 3, found: 1
// expect: 1 error found
