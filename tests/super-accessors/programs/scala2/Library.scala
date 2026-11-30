package accessors.scala2

trait Base { def f(): String = "Base" }
trait T extends Base {
  val x: String = "field"
  override def f(): String = x + ">" + super.f()
}
