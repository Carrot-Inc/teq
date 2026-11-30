enum E { case A, B }
object Main { def main(args: Array[String]): Unit = println(E.fromOrdinal("bad")) }
