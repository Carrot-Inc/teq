// (b) a bound naming a deeper level's parameter: T is bounded below by the polymorphic lambda's own binder X,
// which no outer level may name (dotty's per-variable nesting level, ConstraintHandling.LevelAvoidMap).
object Main {
  def foo[T](f: [X] => X => T): T = ???
  val y = foo([X] => (x: X) => x)
}
