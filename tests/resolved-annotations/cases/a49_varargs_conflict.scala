trait A { @scala.annotation.varargs def f(xs: String*): Int }
class B extends A { def f(xs: String*) = 1; def f(xs: Array[String]) = 2 }
