class V(val n: Int) extends AnyVal
def f(x: V): String = "value"
def f(x: Int): String = "int"
@main def probe(): Unit = println(f(1))
