trait Has { type T }
trait Use { self: Has => def give: T }
def check(a: Use): Any = a.give
@main def run(): Unit = println(1)
