trait Box { type T <: String }
trait Has { val box: Box }
trait Use { self: Has => def get: box.T = ??? }
def check(u: Use): String = u.get
@main def run(): Unit = println(1)
