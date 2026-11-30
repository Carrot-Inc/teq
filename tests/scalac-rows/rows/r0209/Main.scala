trait A { class X(val x: Int) }
trait B { class X(val x: String) }
def use(x: A & B): Unit = { import x.*; val v: x.X = new X("s") }
@main def run(): Unit = println(1)
