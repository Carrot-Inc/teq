package accessors.this_type

trait Parent { def f(x: this.type): String = "Parent" }
trait Calls extends Parent {
  def both: String = super.f(this)
}
