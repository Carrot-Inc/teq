// (a) an instantiated variable and its bare origin observed as two things: the first argument list bounds A (and
// through B >: A, B) before the second is typed; B is then asked against an Int and against a CharSequence.
object Main {
  def two[A, B >: A](a: A)(b: B): (A, B) = (a, b)
  val y = two("s")(1)
  val z = two("s")("t": CharSequence)
}
