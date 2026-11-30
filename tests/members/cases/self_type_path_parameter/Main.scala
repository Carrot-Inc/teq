trait Has { type T = String }
trait Use { self: Has => def take(v: T): Unit = () }
def fresh: Use = ???
def check[A <: Use](a: Use, both: Use & Has, generic: A) = generic.take("s")
@main def run(): Unit = println(1)
