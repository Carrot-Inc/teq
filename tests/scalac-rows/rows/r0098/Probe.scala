trait A { class X }
trait B { class X }
def bad(x: A & B)(v: x.X): A#X = v
@main def run(): Unit = println(1)
