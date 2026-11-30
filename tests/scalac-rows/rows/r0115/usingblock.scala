def f(using x: Int): String = "int"
def f(using x: String): String = "string"
@main def probe(): Unit = println(f(using { val x = 1; x }))
