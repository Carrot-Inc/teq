trait Parent { case class X(n: Int) }
object Child extends Parent
import Child.*
@main def run(): Unit = println(X.unapply(new X(2)).n)
