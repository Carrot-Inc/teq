trait A[T] { def m(x: T): String = "A"; def m(x: Int): String = "I" }
trait S extends A[String] { def get: String = super.m("x") + super.m(3) }
class B extends A[String] { override def m(x: String): String = "B"; override def m(x: Int): String = "J" }
class C extends B with S
@main def run(): Unit = println(new C().get)
