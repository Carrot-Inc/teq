class A derives CanEqual
object Main { def f[T](a: A, b: List[T]): Boolean = a == b; def main(args: Array[String]): Unit = println(f(new A, List(1))) }
