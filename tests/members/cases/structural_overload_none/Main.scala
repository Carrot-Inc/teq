class C { def f(x: Int): String = ""; def f(x: String): Int = 0 }
def check(c: C): AnyRef { def f(x: Boolean): String } = c
@main def run(): Unit = println(1)
