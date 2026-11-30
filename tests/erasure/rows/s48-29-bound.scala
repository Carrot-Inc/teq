// observe check
package ps48_29_bound
class Probe[F[X] <: Array[X]] {
  def f(x: Array[F[Int]] | Array[F[String]]) = 1
  def f(x: Array[Object]) = 2
}
