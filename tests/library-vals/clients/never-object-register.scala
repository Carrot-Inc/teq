package fixtures.never_object_register

object Main { def main(args: Array[String]): Unit = { println(Stock.touch); println(State.entries.mkString(",")); println("registrations=" + State.entries.size) } }
