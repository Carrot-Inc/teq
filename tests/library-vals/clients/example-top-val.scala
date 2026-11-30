package fixtures.example_top_val

object Main { def main(args: Array[String]): Unit = println(Use.read) }
object Use { def read: String = "" + Counter.take(Shelf) + Counter.held.size }
