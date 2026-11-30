trait A
class Z
def f(x: A & Z): String = "intersection"
def f(x: A): String = "trait"
@main def probe(): Unit = println(f(new A {}))
