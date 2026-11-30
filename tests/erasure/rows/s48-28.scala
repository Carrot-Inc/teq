// observe check
package ps48_28
class Probe[F[X] <: Array[Array[X]]] { def f(x: F[Int]) = 1; def f(x: Array[Array[Int]]) = 2 }
