trait A { def f(x: List[Int]): Int }; trait B { def f(x: List[String]): Int }
def ints(x: A & B): Int = x.f(List(1))
def strings(x: A & B): Int = x.f(List("a"))
