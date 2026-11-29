package intersectionabi

object Use:
  def main(args: Array[String]): Unit =
    val both = new Both
    println(Api.keep(both) eq both)
