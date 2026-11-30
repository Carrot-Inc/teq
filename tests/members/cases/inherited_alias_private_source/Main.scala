package p
trait A { private type T = String }
class B extends A { def value: T = "s" }
@main def run(): Unit = println(1)
