trait A { @scala.annotation.varargs def f(xs: Int*): Int }
class B extends A { def f(xs: Int*) = xs.size }
