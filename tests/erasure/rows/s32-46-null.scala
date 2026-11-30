// observe js pappresult.Main
package pappresult
type Id[A] = A
trait H[F[_]] { def read: F[Char] }
class Empty[F[_]] extends H[F] { def read: F[Char] = null.asInstanceOf[F[Char]] }
object Main {
  def focus(h: H[Id]): Int = h.read.toInt
  def main(args: Array[String]): Unit = println(focus(new Empty[Id]))
}
