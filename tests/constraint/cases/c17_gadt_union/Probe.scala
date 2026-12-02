sealed trait T[A]
case class S() extends T[String]
case class I() extends T[Int]
object Main {
 def f[A](t: T[A], x: A): String | Int = t match {
  case _: S => x
  case _: I => x
 }
}
