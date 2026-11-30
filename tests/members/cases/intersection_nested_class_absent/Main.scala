trait A
trait B
def make(p: A & B) = { import p.*; X(1) }
@main def run(): Unit = println(1)
