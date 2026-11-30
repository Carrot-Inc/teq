trait Box[A]
trait Has { type T }
trait Use { self: Has => def give: Box[T]; def take(x: Box[T]): Unit }
def check(a: Use): Unit = {
  val value = a.give
  def accept(b: Use): Unit = b.take(value)
  ()
}
@main def run(): Unit = println(1)
