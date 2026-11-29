package arrayboundedabi

object Use:
  def main(args: Array[String]): Unit =
    println(Api.keep(Array("bound"))(0))
