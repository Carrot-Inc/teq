import p.Child
import Child.*
val factory: Int => Child.X = X.apply
@main def run(): Unit = println(factory(2).n)
