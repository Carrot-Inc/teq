package p
trait A { private[p] type T = String }
class B extends A { def value: T = "s" }
@main def run(): Unit = println(1)
