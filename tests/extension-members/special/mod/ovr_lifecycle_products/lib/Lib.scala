package split
trait P[T] { def f(x: T): T }; class C extends P[String] { override def f(x: String): String = "child" }
