package accessors.twice

trait Base { def f: String = "Base" }
trait Stack extends Base {
  override def f: String = "Stack>" + super.f
}
trait Twice extends Stack {
  override def f: String = "Twice>" + super.f
}
