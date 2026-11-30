trait Mark
trait A extends Mark { type T = Int }
trait B { type T = String }
def check(x: A & B): Mark { type T <: String } = x
@main def run(): Unit = println(1)
