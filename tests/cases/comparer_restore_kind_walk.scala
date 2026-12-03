// A comparison's state given back: kind queries through bounds (`kind_walk`, the references under way pushed and
// popped), then kinds of ordinary applications.
trait Functor[F[_]] { def map[A, B](fa: F[A])(f: A => B): F[B] }
given Functor[List] with { def map[A, B](fa: List[A])(f: A => B) = fa.map(f) }
type Rec[F[_]] = F[Int]
trait Box[F[X] <: Iterable[X]] { def make: F[Int] }

@main def main(): Unit =
  println(summon[Functor[List]].map(List(1, 2))(_ + 1))
  val r: Rec[List] = List(3)
  println(r)
  val b = new Box[List] { def make = List(4) }
  println(b.make)
