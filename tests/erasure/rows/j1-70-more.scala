// observe members pj1_70_more.Probe f
package pj1_70_more
class Base[A] { def f(xs: A*): A = throw new Exception }
class Probe[F[X] <: Array[Array[X]]](b: Base[F[Int]]) { export b.f }
