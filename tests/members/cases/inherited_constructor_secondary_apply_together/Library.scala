package p
trait Parent { case class X(n: Int) { def this(s: String) = this(s.length) } }
object Child extends Parent
