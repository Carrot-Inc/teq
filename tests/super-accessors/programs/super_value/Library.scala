package accessors.value

trait Base { def f: String = "Base" }
trait Value extends Base { override val f: String = "Value" }
trait Calls extends Base { def fromSuper: String = super.f }
