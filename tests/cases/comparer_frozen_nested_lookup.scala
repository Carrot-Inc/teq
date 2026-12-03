// The comparer's lifecycle: a comparison nested through the member lookup under a frozen one adds no constraint. The
// glb of the inferred result `x.T & CharSequence` tests `x.T` against `CharSequence` frozen, and reading `x.T`'s bound
// there meets the bounds the intersection's parts give it by comparisons of their own; `pick`'s `A` is inferred from
// its argument alone afterwards. Then a variable used contravariantly and covariantly, the covariant use a refinement's
// member: it is minimised to `Nothing`, the frozen comparisons met in its inference adding no constraint to it.
trait Lo[+A] { type T <: A }
trait Hi { type T <: CharSequence }
object S extends Lo[String] with Hi { type T = String }
def g(x: Lo[String] & Hi)(y: x.T & CharSequence) = y
def pick[A](x: Lo[A] & Hi)(y: x.T): A = y
trait In[-A]
class Out(val tag: String)
def inner[A]: In[A] = new In[A] {}
def mkOut[A]: Out { val value: List[A] } = new Out("out") { val value: List[A] = Nil }
def outer[A](x: In[A]): (In[A], Out { val value: List[A] }) = (x, mkOut[A])

@main def main(): Unit =
  println(g(S)("str").length)
  val s = pick(S)("picked")
  println(s.length)
  val w: CharSequence = pick[CharSequence](S)("wide")
  println(w)
  val result = outer(inner)
  val check: Out { val value: List[Nothing] } = result._2
  println(check.tag)
