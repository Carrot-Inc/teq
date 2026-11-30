class Z
class S[A]
trait TC[A]
given base: TC[Z] = new TC[Z] {}
given step[A](using TC[A]): TC[S[A]] = new TC[S[A]] {}
@main def test(): Unit = { summon[TC[S[S[S[S[S[S[S[S[S[S[S[S[S[S[S[S[S[S[S[S[S[S[S[S[S[S[S[S[S[S[S[S[Z]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]; println("ok") }
