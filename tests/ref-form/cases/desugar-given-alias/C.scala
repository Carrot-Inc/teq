package p
import O.given
class C {
  def take(v: O.Tag): O.Tag = v
  val rhs: O.Tag = summon[O.Tag]
  val arg: O.Tag = take(summon[O.Tag])
}
