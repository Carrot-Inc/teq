package accessors.missing

trait Base { def f(): String }
trait T extends Base {
  abstract override def f(): String = super.f()
}
