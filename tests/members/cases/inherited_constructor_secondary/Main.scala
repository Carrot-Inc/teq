trait Parent { case class X(n: Int) { def this(s: String) = this(s.length) } }
object Child extends Parent
def check = { import Child.*; X("abc") }
@main def run(): Unit = println(1)
