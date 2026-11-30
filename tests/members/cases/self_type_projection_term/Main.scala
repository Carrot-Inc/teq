trait Box { def len: Int }
trait Has { val box: Box }
trait Use { self: Has => def get: box.type = box }
def check(u: Use): Int = u.get.len
@main def run(): Unit = println(1)
