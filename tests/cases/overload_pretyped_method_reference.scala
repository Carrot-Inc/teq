// An argument of an overloaded method is typed before an alternative is chosen against a function
// type where the alternatives each take, for it, a function or a partial function of the same
// parameter types: the function of those types and a wildcard's result (dotty's `pretypeArgs`,
// Applications.scala 2839 to 2882, which takes every argument and no function literal alone). So a
// method named there is expanded with those parameter types: `pure`, whose parameter is by-name, as
// a `String => Option[String]`, where alone it is a `(=> Any) => Option[Any]` that no alternative
// takes. The alternative chosen is the one that takes a function. `recovering` is the call under
// an expected type that leaves the result open, the argument's type a type parameter.
def pure[A](a: => A): Option[A] = Some(a)
def id[A](a: A): List[A] = List(a)
def bounded[A <: CharSequence](a: => A): Int = a.length
def length(s: String): Int = s.length
def pair[A](a: => A, n: Int): (A, Int) = (a, n)
class R[A, B](b: B):
  def andThen[C](k: B => C): String = s"function ${k(b)}"
  def andThen[C](k: PartialFunction[B, C]): String = s"partial function ${k(b)}"
  def both[C](k: (B, Int) => C): String = s"both ${k(b, 1)}"
  def both[C](k: (B, Int) => C, n: Int = 2): String = s"both $n ${k(b, n)}"
def catchSome[R](handler: PartialFunction[Throwable, Option[R]]): Option[R] =
  handler.applyOrElse(new IllegalStateException("state"), _ => None)
def recovering[A](recover: PartialFunction[Throwable, A]): Option[A] = catchSome(recover.andThen(pure))
@main def run(): Unit =
  val recover: PartialFunction[Int, String] = { case 1 => "one" }
  val f = recover.andThen(pure)
  println(f(1))
  println(f.isDefinedAt(2))
  val r = new R[Int, String]("two")
  println(r.andThen(pure))
  println(r.andThen(id))
  println(r.andThen(bounded))
  println(r.andThen(length))
  println(r.both(pair))
  println(r.both(pair, 3))
  println(recovering { case e: IllegalStateException => e.getMessage })
  println(recovering { case e: IllegalArgumentException => e.getMessage })
