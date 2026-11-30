trait A { type T = String }
trait B { type T = String }
def check(x: A & B): AnyRef { type T <: String } = x
@main def run(): Unit = println(1)
