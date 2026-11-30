trait Has { type T; val box: T }
trait Use { self: Has => def get: box.type = box }
def check(u: Use): String = u.get
@main def run(): Unit = println(1)
