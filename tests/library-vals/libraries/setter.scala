package fixtures.setter

trait T { val x: Int = { println("trait-rhs"); 1 } }
class C(override val x: Int) extends T
