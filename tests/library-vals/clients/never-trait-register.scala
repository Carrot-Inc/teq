package fixtures.never_trait_register

object Main { def main(args: Array[String]): Unit = { println(Stock.touch); println(State.entries.mkString(",")); println("registrations=" + State.entries.size) } }
