class A { def ==(i: Int): String = "custom" }
object Main { def f[T <: A](a: T): String = a == 1; def main(args: Array[String]): Unit = println(f(new A)) }
