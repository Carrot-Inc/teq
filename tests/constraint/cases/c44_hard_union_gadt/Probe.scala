sealed trait S[A]
case object Both extends S[String | Int]
object Main {
 def f[A](s:S[A],x:A): String | Int = s match { case Both => x }
}
