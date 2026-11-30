trait Box[A] { type T = A }
trait Has { val box: Box[String] }
trait Use { self: Has => def get: box.T = ??? }
def check[A <: Use](u: Has & Use): String = u.get
@main def run(): Unit = println(1)
