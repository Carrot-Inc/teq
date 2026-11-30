trait F { private val f: String = "x" }
trait B { val f: Int = 1 }
trait C extends B { self: F => val g: Int = f }
