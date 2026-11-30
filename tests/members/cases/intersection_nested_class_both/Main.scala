trait A { class X(val v: Int) }
trait B { class X(val v: String) }
def make(p: A & B) = { import p.*; X("s") }
@main def run(): Unit = println(1)
