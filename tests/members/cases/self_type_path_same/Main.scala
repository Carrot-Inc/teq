trait Has { type T }
trait Use { self: Has => def give: T; def take(x: T): Unit }
def check(a: Use): Unit = a.take(a.give)
@main def run(): Unit = println(1)
