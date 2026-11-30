package fixtures.never_object_write

object Main { def main(args: Array[String]): Unit = { println(Stock.touch); println(State.n); println("writes=" + State.writes) } }
