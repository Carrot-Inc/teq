trait Parent { case class X(n: Int) }
object Child extends Parent
import Child.*
val factory: Int => Child.X = X.apply
@main def run(): Unit = println(factory(2).n)
