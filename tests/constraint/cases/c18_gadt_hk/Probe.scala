sealed trait Shape[F[_]]
case object Lists extends Shape[List]
object Main {
 def convert[F[_], A](s: Shape[F], x: F[A]): List[A] = s match {
  case Lists => x
 }
}
