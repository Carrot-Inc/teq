// (b) a bound naming a deeper level's class: T is bounded below by a class local to the lambda's body.
object Main {
  def foo[T](f: Int => T): T = f(0)
  val y = foo { x => class L; new L }
}
