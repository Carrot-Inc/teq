package lib
trait A[T] { def f(x: T): Int }; trait B { def f(x: String): Int = 22 }; class C extends A[String] with B
trait P { def f(x: Int): Int = 11 }; class D extends P { def f(x: => Int): Int = 22 }
