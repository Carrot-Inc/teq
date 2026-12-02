trait Lo { type X >: Int | String }
trait Hi { type X <: Int & String }
object Main {
 def pick[A](a:A, f: Lo & Hi => A): A = a
 val y = pick(1, x => (??? : x.X))
 val bad: String = y
}
