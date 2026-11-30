trait A { type T = Int }
trait B { type T = String }
def bad(x: A & B)(v: x.T): String = v
@main def run(): Unit = println(1)
